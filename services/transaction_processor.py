"""
Transaction Processor - Orquestra operações financeiras complexas

Este serviço coordena operações que envolvem múltiplos componentes:
- Combina WalletService e TaxCalculator
- Processa fluxos completos de pagamento
- Gerencia transações de escrow
- Controla liberação de garantias

Garante atomicidade e consistência em operações complexas.
"""

from typing import Tuple, Optional, Dict, Any
import logging
from datetime import datetime
from app import db
from models import User, OrdemServico, AdminUser, Configuracao
from services.wallet_service import WalletService
from services.tax_calculator import TaxCalculator
from escrow_models import EscrowWallet, EscrowTransaction
from services.escrow_service import EscrowService


class TransactionResult:
    """Resultado de uma operação de transação"""
    
    def __init__(self, success: bool, message: str, data: Dict[str, Any] = None):
        self.success = success
        self.message = message
        self.data = data or {}
        self.timestamp = datetime.now()
    
    def __str__(self):
        return f"TransactionResult(success={self.success}, message='{self.message}')"


class TransactionProcessor:
    """Processador de transações financeiras complexas"""
    
    @staticmethod
    def process_order_acceptance(cliente_id: int, ordem_id: int) -> TransactionResult:
        """
        Processa aceitação completa de uma ordem de serviço
        
        Args:
            cliente_id: ID do cliente
            ordem_id: ID da ordem
            
        Returns:
            TransactionResult: Resultado da operação
        """
        try:
            # Validações iniciais
            ordem = OrdemServico.query.get(ordem_id)
            if not ordem:
                return TransactionResult(False, "Ordem não encontrada")
            
            if ordem.status != 'pendente':
                return TransactionResult(False, "Ordem não está pendente")
            
            cliente = User.query.get(cliente_id)
            if not cliente:
                return TransactionResult(False, "Cliente não encontrado")
            
            valor_servico = float(ordem.valor)
            
            # Calcular taxas usando TaxCalculator
            tax_calculation = TaxCalculator.calculate_service_taxes(valor_servico)
            
            # CORREÇÃO: Cliente deve bloquear valor + taxa de contestação para cobertura total
            taxa_contestacao_config = Configuracao.query.filter_by(chave='taxa_contestacao').first()
            taxa_contestacao = float(taxa_contestacao_config.valor) / 100 if taxa_contestacao_config else 0.15
            valor_taxa_contestacao = valor_servico * taxa_contestacao
            valor_total_bloqueio_cliente = valor_servico + valor_taxa_contestacao
            
            # Verificar se cliente tem tokens suficientes para valor + taxa de contestação
            if not WalletService.has_sufficient_balance(cliente_id, valor_total_bloqueio_cliente):
                saldo_atual = WalletService.get_balance(cliente_id)
                return TransactionResult(
                    False, 
                    f"Saldo insuficiente! Necessário: {valor_total_bloqueio_cliente:.2f} tokens (serviço: {valor_servico:.2f} + taxa contestação: {valor_taxa_contestacao:.2f}), disponível: {saldo_atual:.2f} tokens"
                )
            
            # Bloquear tokens do cliente (valor + taxa de contestação) como garantia total
            sucesso_bloqueio, novo_saldo = WalletService.block_tokens_guarantee(
                cliente_id,
                valor_total_bloqueio_cliente,
                f'Pagamento + taxa contestação garantido - OS #{ordem.id}',
                ordem.id
            )
            
            if not sucesso_bloqueio:
                return TransactionResult(False, "Erro ao bloquear tokens para garantia")
            
            # Atualizar status da ordem
            ordem.status = 'aceito'
            ordem.cliente_id = cliente_id
            
            # Verificar garantia do prestador
            prestador_id = ordem.prestador_id
            garantia_necessaria = tax_calculation.guarantee_amount
            
            # CORREÇÃO: Verificar se prestador já tem tokens suficientes EM GARANTIA para esta ordem
            # O prestador deve ter BLOQUEADO a garantia quando criou a ordem
            saldo_garantia_prestador = WalletService.get_guaranteed_balance(prestador_id)
            
            if saldo_garantia_prestador < garantia_necessaria:
                # Reverter bloqueio do cliente
                WalletService.release_tokens_guarantee(
                    cliente_id, valor_servico, 
                    f'Reversão - prestador sem garantia - OS #{ordem.id}', 
                    ordem.id
                )
                return TransactionResult(
                    False, 
                    f"Prestador não possui garantia suficiente em depósito ({garantia_necessaria:.2f} tokens necessários, {saldo_garantia_prestador:.2f} em garantia)"
                )
            
            # CORREÇÃO: O prestador JÁ DEVE ter bloqueado a garantia quando criou a ordem
            # Apenas confirmar que a garantia está disponível (já verificamos acima)
            logging.info(f"TransactionProcessor.process_order_acceptance: Prestador {prestador_id} tem {saldo_garantia_prestador:.2f} tokens em garantia para ordem {ordem_id}")
            
            # SIMPLIFICADO: Tokens já estão bloqueados, apenas registrar que ordem foi aceita
            # Cliente tem tokens bloqueados: valor_servico + taxa_contestacao
            # Prestador tem tokens bloqueados: garantia
            # Quando o serviço for concluído, os tokens serão transferidos
            
            logging.info(f"Ordem {ordem_id} aceita com sucesso:")
            logging.info(f"  Cliente tem bloqueado: {valor_total_bloqueio_cliente:.2f} TC")
            logging.info(f"  Prestador tem em garantia: {garantia_necessaria:.2f} TC")
            
            db.session.commit()
            
            logging.info(f"TransactionProcessor.process_order_acceptance: Ordem {ordem_id} aceita com sucesso")
            
            return TransactionResult(
                True,
                f"Ordem aceita com sucesso! {valor_servico:.2f} tokens bloqueados como pagamento.",
                {
                    'ordem_id': ordem.id,
                    'valor_bloqueado': valor_servico,
                    'garantia_prestador': garantia_necessaria,
                    'novo_saldo_cliente': novo_saldo,
                    'tax_breakdown': TaxCalculator.get_fee_breakdown(valor_servico)
                }
            )
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"TransactionProcessor.process_order_acceptance error: {e}")
            return TransactionResult(False, f"Erro interno: {str(e)}")
    
    @staticmethod
    def process_service_completion(ordem_id: int, nota_cliente: int, 
                                   comentario: str = "") -> TransactionResult:
        """
        Processa conclusão e pagamento de um serviço
        
        Args:
            ordem_id: ID da ordem
            nota_cliente: Nota de avaliação (1-5)
            comentario: Comentário da avaliação
            
        Returns:
            TransactionResult: Resultado da operação
        """
        try:
            # Validações
            ordem = OrdemServico.query.get(ordem_id)
            if not ordem:
                return TransactionResult(False, "Ordem não encontrada")
            
            if ordem.status != 'aguardando_confirmacao_cliente':
                return TransactionResult(False, "Ordem não está aguardando confirmação")
            
            if not (1 <= nota_cliente <= 5):
                return TransactionResult(False, "Nota deve ser entre 1 e 5")
            
            valor_servico = float(ordem.valor)
            cliente_id = ordem.cliente_id
            prestador_id = ordem.prestador_id
            
            # Calcular taxas
            tax_calculation = TaxCalculator.calculate_service_taxes(valor_servico)
            
            # Obter admin para receber taxas
            admin = AdminUser.query.filter_by(papel='admin').first()
            admin_user = User.query.filter_by(email=admin.email).first() if admin else None
            
            if not admin_user:
                return TransactionResult(False, "Erro: administrador não encontrado")
            
            # FLUXO CORRIGIDO - Taxa descontada do valor do serviço
            
            # 1. Transferir valor líquido (95%) do cliente para o prestador
            valor_liquido_prestador = tax_calculation.net_amount  # 95% do valor
            sucesso_pagamento, msg = WalletService.transfer_tokens_from_guarantee(
                cliente_id,
                prestador_id,
                valor_liquido_prestador,
                f'Pagamento pelo serviço - OS #{ordem.id} (nota: {nota_cliente}/5)'
            )
            
            if not sucesso_pagamento:
                return TransactionResult(False, f"Erro ao transferir pagamento: {msg}")
            
            # 2. Transferir taxa da plataforma (5%) do cliente para admin
            sucesso_taxa, msg = WalletService.transfer_tokens_from_guarantee(
                cliente_id,
                admin_user.id,
                tax_calculation.platform_fee,
                f'Taxa da plataforma (5%) - OS #{ordem.id}'
            )
            
            if not sucesso_taxa:
                logging.error(f"Erro ao cobrar taxa da plataforma: {msg}")
            
            # 3. Liberar garantia do prestador
            prestador_wallet = WalletService.get_user_wallet(prestador_id)
            WalletService.release_tokens_guarantee(
                prestador_wallet,
                tax_calculation.guarantee_amount,
                f'Liberação da garantia - serviço concluído - OS #{ordem.id}',
                ordem_id
            )
            
            # 4. IMPORTANTE: Liberar o valor principal bloqueado do cliente
            # O transfer_tokens_from_guarantee transfere mas não desbloqueia automaticamente
            cliente_wallet = WalletService.get_user_wallet(cliente_id)
            WalletService.release_tokens_guarantee(
                cliente_wallet,
                valor_servico,  # Liberar o valor do serviço que foi bloqueado
                f'Liberação do pagamento após transferência - OS #{ordem.id}',
                ordem_id
            )
            
            # 5. Liberar taxa de contestação do cliente (não foi usada)
            taxa_contestacao = valor_servico * 0.15  # 15% taxa de contestação
            WalletService.release_tokens_guarantee(
                cliente_wallet,
                taxa_contestacao,
                f'Liberação taxa contestação não utilizada - OS #{ordem.id}',
                ordem_id
            )
            
            logging.info(f"Pagamento concluído para ordem {ordem_id}:")
            logging.info(f"  Cliente pagou: {valor_servico:.2f} TC")
            logging.info(f"  Prestador recebeu: {valor_liquido_prestador:.2f} TC (95%)")
            logging.info(f"  Taxa plataforma para admin: {tax_calculation.platform_fee:.2f} TC (5%)")
            logging.info(f"  Garantia prestador liberada: {tax_calculation.guarantee_amount:.2f} TC")
            logging.info(f"  Valor principal cliente liberado: {valor_servico:.2f} TC")
            logging.info(f"  Taxa contestação cliente liberada: {taxa_contestacao:.2f} TC")
            
            # 4. Atualizar ordem
            ordem.status = 'finalizado'
            ordem.nota_cliente = nota_cliente
            ordem.comentario_avaliacao = comentario
            ordem.data_finalizacao = datetime.now()
            
            db.session.commit()
            
            logging.info(f"TransactionProcessor.process_service_completion: Serviço {ordem_id} finalizado com nota {nota_cliente}")
            
            return TransactionResult(
                True,
                f"Serviço confirmado! O prestador recebeu {tax_calculation.net_amount:.2f} tokens.",
                {
                    'ordem_id': ordem.id,
                    'nota': nota_cliente,
                    'valor_prestador': tax_calculation.net_amount,
                    'taxa_plataforma': tax_calculation.platform_fee,
                    'garantia_liberada': tax_calculation.guarantee_amount
                }
            )
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"TransactionProcessor.process_service_completion error: {e}")
            return TransactionResult(False, f"Erro interno: {str(e)}")
    
    @staticmethod
    def process_order_cancellation(ordem_id: int, cancelled_by: str) -> TransactionResult:
        """
        Processa cancelamento de uma ordem
        
        Args:
            ordem_id: ID da ordem
            cancelled_by: Quem cancelou ('cliente' ou 'prestador')
            
        Returns:
            TransactionResult: Resultado da operação
        """
        try:
            ordem = OrdemServico.query.get(ordem_id)
            if not ordem:
                return TransactionResult(False, "Ordem não encontrada")
            
            valor_servico = float(ordem.valor)
            tax_calculation = TaxCalculator.calculate_service_taxes(valor_servico)
            
            # Obter admin para receber penalidades
            admin = AdminUser.query.filter_by(papel='admin').first()
            admin_user = User.query.filter_by(email=admin.email).first() if admin else None
            
            if cancelled_by == 'prestador':
                # Prestador cancela: paga penalidade
                prestador_id = ordem.prestador_id
                
                # Cobrar penalidade da garantia do prestador
                sucesso_penalidade, _ = WalletService.transfer_tokens_from_guarantee(
                    prestador_id,
                    admin_user.id if admin_user else 1,
                    tax_calculation.penalty_fee,
                    f'Penalidade por cancelamento - OS #{ordem.id}'
                )
                
                # Penalidade já foi transferida para admin no transfer_tokens_from_guarantee
                
                # Liberar restante da garantia do prestador
                garantia_restante = tax_calculation.guarantee_amount - tax_calculation.penalty_fee
                if garantia_restante > 0:
                    prestador_wallet = WalletService.get_user_wallet(prestador_id)
                    WalletService.release_tokens_guarantee(
                        prestador_wallet,
                        garantia_restante,
                        f'Liberação parcial de garantia - OS #{ordem.id}',
                        ordem.id
                    )
                
                # Liberar tokens do cliente (incluindo taxa de contestação)
                if ordem.cliente_id:
                    # Calcular taxa de contestação que foi bloqueada
                    taxa_contestacao_config = Configuracao.query.filter_by(chave='taxa_contestacao').first()
                    taxa_contestacao = float(taxa_contestacao_config.valor) / 100 if taxa_contestacao_config else 0.15
                    valor_taxa_contestacao = valor_servico * taxa_contestacao
                    
                    # Cliente tinha bloqueado: valor_servico + taxa_contestacao
                    total_bloqueado_cliente = valor_servico + valor_taxa_contestacao
                    
                    cliente_wallet = WalletService.get_user_wallet(ordem.cliente_id)
                    WalletService.release_tokens_guarantee(
                        cliente_wallet,
                        total_bloqueado_cliente,
                        f'Liberação total - cancelamento por prestador - OS #{ordem.id}',
                        ordem.id
                    )
                
                mensagem = f"Ordem cancelada. Penalidade de {tax_calculation.penalty_fee:.2f} tokens aplicada ao prestador."
                
            elif cancelled_by == 'cliente':
                # Cliente cancela ordem aceita: também paga penalidade
                cliente_id = ordem.cliente_id
                
                if ordem.status == 'aceito':
                    # Cliente paga penalidade ao cancelar ordem aceita
                    penalidade_cliente = tax_calculation.penalty_fee  # 10% do valor
                    
                    # Calcular taxa de contestação que foi bloqueada
                    taxa_contestacao_config = Configuracao.query.filter_by(chave='taxa_contestacao').first()
                    taxa_contestacao = float(taxa_contestacao_config.valor) / 100 if taxa_contestacao_config else 0.15
                    valor_taxa_contestacao = valor_servico * taxa_contestacao
                    
                    # Cobrar penalidade do cliente
                    sucesso_penalidade, _ = WalletService.transfer_tokens_from_guarantee(
                        cliente_id,
                        admin_user.id if admin_user else 1,
                        penalidade_cliente,
                        f'Penalidade por cancelamento - OS #{ordem.id}'
                    )
                    
                    # Penalidade já foi transferida para admin no transfer_tokens_from_guarantee
                    
                    # Liberar o restante dos tokens do cliente
                    # Cliente tinha bloqueado: valor_servico + taxa_contestacao
                    # Deve liberar: (valor_servico + taxa_contestacao) - penalidade
                    total_bloqueado = valor_servico + valor_taxa_contestacao
                    tokens_restantes = total_bloqueado - penalidade_cliente
                    
                    if tokens_restantes > 0:
                        cliente_wallet = WalletService.get_user_wallet(cliente_id)
                        WalletService.release_tokens_guarantee(
                            cliente_wallet,
                            tokens_restantes,
                            f'Liberação parcial - cancelamento com penalidade - OS #{ordem.id}',
                            ordem.id
                        )
                    
                    mensagem = f"Ordem cancelada. Penalidade de {penalidade_cliente:.2f} tokens aplicada ao cliente."
                else:
                    # Se ordem não está aceita, libera tudo sem penalidade
                    cliente_wallet = WalletService.get_user_wallet(cliente_id)
                    WalletService.release_tokens_guarantee(
                        cliente_wallet,
                        valor_servico,
                        f'Liberação - cancelamento por cliente - OS #{ordem.id}',
                        ordem.id
                    )
                    mensagem = "Ordem cancelada pelo cliente. Todos os tokens foram liberados."
                
                # Liberar garantia completa do prestador (prestador não tem culpa)
                prestador_wallet = WalletService.get_user_wallet(ordem.prestador_id)
                WalletService.release_tokens_guarantee(
                    prestador_wallet,
                    tax_calculation.guarantee_amount,
                    f'Liberação completa - cancelamento por cliente - OS #{ordem.id}',
                    ordem.id
                )
            
            else:
                return TransactionResult(False, "Tipo de cancelamento inválido")
            
            # Atualizar ordem
            ordem.status = 'cancelado'
            ordem.data_cancelamento = datetime.now()
            ordem.cancelado_por = cancelled_by
            
            db.session.commit()
            
            logging.info(f"TransactionProcessor.process_order_cancellation: Ordem {ordem_id} cancelada por {cancelled_by}")
            
            return TransactionResult(True, mensagem, {
                'ordem_id': ordem.id,
                'cancelled_by': cancelled_by,
                'penalty_applied': tax_calculation.penalty_fee if cancelled_by == 'prestador' else 0
            })
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"TransactionProcessor.process_order_cancellation error: {e}")
            return TransactionResult(False, f"Erro interno: {str(e)}")
    
    @staticmethod
    def process_contestation_resolution(ordem_id: int, decisao: str, admin_id: int, motivo: str = "") -> TransactionResult:
        """
        Resolve uma contestação a favor do cliente ou prestador
        
        Args:
            ordem_id: ID da ordem contestada
            decisao: 'cliente' ou 'prestador' - quem ganha a disputaço
            admin_id: ID do administrador que resolve
            motivo: Motivo da decisão
            
        Returns:
            TransactionResult: Resultado da operação
        """
        try:
            # Validações
            ordem = OrdemServico.query.get(ordem_id)
            if not ordem:
                return TransactionResult(False, "Ordem não encontrada")
            
            if ordem.status != 'contestado':
                return TransactionResult(False, "Ordem não está contestada")
            
            if decisao not in ['cliente', 'prestador']:
                return TransactionResult(False, "Decisão deve ser 'cliente' ou 'prestador'")
            
            valor_servico = float(ordem.valor)
            cliente_id = ordem.cliente_id
            prestador_id = ordem.prestador_id
            
            # Calcular taxas
            from services.tax_calculator import TaxCalculator
            tax_calculation = TaxCalculator.calculate_service_taxes(valor_servico)
            
            # Buscar escrows da ordem
            from services.escrow_service import EscrowService
            escrows = EscrowWallet.query.filter_by(ordem_id=ordem_id).all()
            
            if not escrows:
                logging.warning(f"Nenhuma carteira de escrow encontrada para ordem {ordem_id}")
                return TransactionResult(False, "Escrows não encontrados para resolução")
            
            # Mapear escrows por tipo
            escrow_map = {escrow.escrow_type: escrow for escrow in escrows}
            cliente_wallet = WalletService.get_user_wallet(cliente_id)
            prestador_wallet = WalletService.get_user_wallet(prestador_id)
            admin_wallet = WalletService.get_admin_wallet()
            
            if decisao == 'cliente':
                # Cliente ganha - devolver tudo para o cliente
                # 1. Devolver valor principal
                escrow_principal = escrow_map.get(EscrowType.PRINCIPAL)
                if escrow_principal:
                    sucesso, msg = EscrowService.release_escrow(
                        escrow_principal,
                        cliente_wallet.wallet_address,
                        admin_id,
                        f'Contestação resolvida a favor do cliente - OS #{ordem_id}: {motivo}'
                    )
                    if not sucesso:
                        logging.error(f"Erro ao devolver valor principal: {msg}")
                
                # 2. Taxa vai para admin (já era da plataforma)
                escrow_taxa = escrow_map.get(EscrowType.PLATFORM_FEE)
                if escrow_taxa:
                    sucesso, msg = EscrowService.release_escrow(
                        escrow_taxa,
                        admin_wallet.wallet_address,
                        admin_id,
                        f'Taxa mantida pela plataforma - contestação cliente - OS #{ordem_id}'
                    )
                
                # 3. Garantia do prestador vai para admin como penalidade
                escrow_garantia = escrow_map.get(EscrowType.GUARANTEE)
                if escrow_garantia:
                    sucesso, msg = EscrowService.release_escrow(
                        escrow_garantia,
                        admin_wallet.wallet_address,
                        admin_id,
                        f'Penalidade por contestação perdida - prestador - OS #{ordem_id}'
                    )
                
                resultado_msg = f"Contestação resolvida a favor do CLIENTE. Valores devolvidos e prestador penalizado."
            
            else:  # prestador ganha
                # Prestador ganha - pagar prestador normalmente
                # 1. Valor principal para prestador
                escrow_principal = escrow_map.get(EscrowType.PRINCIPAL)
                if escrow_principal:
                    sucesso, msg = EscrowService.release_escrow(
                        escrow_principal,
                        prestador_wallet.wallet_address,
                        admin_id,
                        f'Pagamento principal - contestação resolvida a favor do prestador - OS #{ordem_id}: {motivo}'
                    )
                
                # 2. Taxa para admin
                escrow_taxa = escrow_map.get(EscrowType.PLATFORM_FEE)
                if escrow_taxa:
                    sucesso, msg = EscrowService.release_escrow(
                        escrow_taxa,
                        admin_wallet.wallet_address,
                        admin_id,
                        f'Taxa da plataforma - contestação prestador - OS #{ordem_id}'
                    )
                
                # 3. Garantia de volta para prestador
                escrow_garantia = escrow_map.get(EscrowType.GUARANTEE)
                if escrow_garantia:
                    sucesso, msg = EscrowService.release_escrow(
                        escrow_garantia,
                        prestador_wallet.wallet_address,
                        admin_id,
                        f'Liberação da garantia - contestação ganha - OS #{ordem_id}'
                    )
                
                # Penalidade para cliente (taxa de contestação adicional)
                penalidade_cliente = valor_servico * 0.10  # 10% de penalidade
                sucesso_penalidade, _ = WalletService.transfer_tokens(
                    cliente_id,
                    admin_id,
                    penalidade_cliente,
                    f'Penalidade por contestação perdida - cliente - OS #{ordem_id}'
                )
                
                resultado_msg = f"Contestação resolvida a favor do PRESTADOR. Cliente penalizado em {penalidade_cliente:.2f} TC."
            
            # Atualizar ordem
            ordem.status = 'finalizado'
            ordem.resolucao_admin = f"Decisão: {decisao.upper()} - {motivo}"
            ordem.resolvido_por_admin = admin_id
            ordem.data_resolucao_admin = datetime.now()
            
            db.session.commit()
            
            logging.info(f"TransactionProcessor.process_contestation_resolution: Ordem {ordem_id} resolvida a favor de {decisao}")
            
            return TransactionResult(
                True,
                resultado_msg,
                {
                    'ordem_id': ordem_id,
                    'decisao': decisao,
                    'resolvido_por': admin_id,
                    'motivo': motivo
                }
            )
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"TransactionProcessor.process_contestation_resolution error: {e}")
            return TransactionResult(False, f"Erro interno: {str(e)}")
    
    @staticmethod
    def process_token_purchase(user_id: int, amount: float) -> TransactionResult:
        """
        Processa compra de tokens de um usuário
        
        Args:
            user_id: ID do usuário
            amount: Quantidade de tokens
            
        Returns:
            TransactionResult: Resultado da operação
        """
        try:
            if amount <= 0 or amount > 10000:
                return TransactionResult(False, "Quantidade deve ser entre 1 e 10.000 tokens")
            
            # Vender tokens do admin para o usuário
            sucesso, mensagem = WalletService.sell_tokens_to_user(
                user_id,
                amount,
                f"Compra de {amount} tokens"
            )
            
            if sucesso:
                novo_saldo = WalletService.get_balance(user_id)
                logging.info(f"TransactionProcessor.process_token_purchase: Usuário {user_id} comprou {amount} tokens")
                
                return TransactionResult(
                    True,
                    f"{amount:.2f} tokens adquiridos com sucesso!",
                    {
                        'amount_purchased': amount,
                        'new_balance': novo_saldo,
                        'admin_balance': WalletService.get_admin_balance()
                    }
                )
            else:
                return TransactionResult(False, mensagem)
            
        except Exception as e:
            logging.error(f"TransactionProcessor.process_token_purchase error: {e}")
            return TransactionResult(False, f"Erro interno: {str(e)}")
    
    @staticmethod
    def get_order_financial_summary(ordem_id: int) -> Dict[str, Any]:
        """
        Obtém resumo financeiro completo de uma ordem
        
        Args:
            ordem_id: ID da ordem
            
        Returns:
            Dict com resumo financeiro
        """
        try:
            ordem = OrdemServico.query.get(ordem_id)
            if not ordem:
                return {'error': 'Ordem não encontrada'}
            
            valor_servico = float(ordem.valor)
            breakdown = TaxCalculator.get_fee_breakdown(valor_servico)
            
            # Saldos atuais
            cliente_balance = WalletService.get_balance(ordem.cliente_id) if ordem.cliente_id else 0
            prestador_balance = WalletService.get_balance(ordem.prestador_id)
            
            return {
                'ordem_id': ordem.id,
                'status': ordem.status,
                'valor_servico': valor_servico,
                'breakdown': breakdown,
                'saldos': {
                    'cliente': cliente_balance,
                    'prestador': prestador_balance,
                    'admin': WalletService.get_admin_balance()
                },
                'blocked_amounts': {
                    'cliente_payment': valor_servico if ordem.status in ['aceito', 'em_andamento', 'aguardando_confirmacao_cliente'] else 0,
                    'prestador_guarantee': breakdown['guarantee_amount'] if ordem.status in ['aceito', 'em_andamento', 'aguardando_confirmacao_cliente'] else 0
                }
            }
            
        except Exception as e:
            logging.error(f"TransactionProcessor.get_order_financial_summary error: {e}")
            return {'error': f'Erro interno: {str(e)}'}