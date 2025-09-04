import logging
from decimal import Decimal
from datetime import datetime
from typing import Dict, Any, Optional, Tuple
from dataclasses import dataclass

from app import db
from models import User, OrdemServico, AdminUser, Configuracao
from services.wallet_service import WalletService
from services.tax_calculator import TaxCalculator
from escrow_models import EscrowWallet, EscrowType
from wallet_models import Wallet, WalletTransaction

@dataclass
class TransactionResult:
    """Result of a transaction operation"""
    success: bool
    message: str
    data: Optional[Dict[str, Any]] = None

class TransactionProcessor:
    """
    Centralized transaction processor that handles all financial operations
    ensuring consistency and proper audit trail
    """
    
    @staticmethod
    def process_order_acceptance(cliente_id: int, ordem_id: int) -> TransactionResult:
        """
        Processa a aceitação de uma ordem pelo cliente
        - Bloqueia tokens do cliente (valor + taxa contestação)
        - Atualiza status da ordem
        
        Args:
            cliente_id: ID do cliente aceitando a ordem
            ordem_id: ID da ordem sendo aceita
            
        Returns:
            TransactionResult: Resultado da operação
        """
        try:
            # Validar ordem
            ordem = OrdemServico.query.get(ordem_id)
            if not ordem:
                return TransactionResult(False, "Ordem não encontrada")
            
            if ordem.status != 'pendente':
                if ordem.status == 'aceito':
                    return TransactionResult(False, "Esta ordem já foi aceita")
                elif ordem.status == 'rejeitado':
                    return TransactionResult(False, "Esta ordem foi rejeitada e não pode ser aceita")
                else:
                    return TransactionResult(False, f"Ordem em status {ordem.status} não pode ser aceita")
            
            # Validar cliente
            cliente = User.query.get(cliente_id)
            if not cliente:
                return TransactionResult(False, "Cliente não encontrado")
            
            valor_servico = float(ordem.valor)
            
            # Calcular taxas usando TaxCalculator
            tax_calculation = TaxCalculator.calculate_service_taxes(valor_servico)
            
            # Calcular taxa de contestação
            taxa_contestacao_config = Configuracao.query.filter_by(chave='taxa_contestacao').first()
            if taxa_contestacao_config:
                taxa_contestacao = float(taxa_contestacao_config.valor) / 100
            else:
                taxa_contestacao = 0.15  # 15% default
            
            valor_taxa_contestacao = valor_servico * taxa_contestacao
            
            # Total que o cliente precisa ter bloqueado
            valor_total_bloqueio_cliente = valor_servico + valor_taxa_contestacao
            
            # Verificar saldo do cliente
            saldo_cliente = WalletService.get_balance(cliente_id)
            if saldo_cliente < valor_total_bloqueio_cliente:
                faltando = valor_total_bloqueio_cliente - saldo_cliente
                return TransactionResult(
                    False, 
                    f"Saldo insuficiente! Você precisa de {valor_total_bloqueio_cliente:.2f} tokens. Faltam {faltando:.2f} tokens.",
                    {'saldo_atual': saldo_cliente, 'necessario': valor_total_bloqueio_cliente}
                )
            
            # BLOQUEIO 1: Bloquear tokens do cliente (valor + taxa contestação)
            novo_saldo = cliente.block_tokens_guarantee(
                valor_total_bloqueio_cliente,
                f'Pagamento + taxa contestação garantido - OS #{ordem.id}',
                ordem.id
            )
            
            if novo_saldo is False:
                return TransactionResult(False, "Erro ao bloquear tokens do cliente")
            
            logging.info(f"Tokens bloqueados: {valor_total_bloqueio_cliente} TC na carteira {WalletService.get_user_wallet(cliente_id).wallet_address}")
            logging.info(f"TokenService.block_tokens_guarantee: {valor_total_bloqueio_cliente} tokens bloqueados para usuário {cliente_id}. Saldo disponível: {novo_saldo:.2f}")
            
            # GARANTIA DO PRESTADOR: Já foi bloqueada quando a ordem foi criada
            # Apenas registrar no log para auditoria
            garantia_necessaria = tax_calculation.guarantee_amount
            logging.info(f"TransactionProcessor.process_order_acceptance: Prestador {ordem.prestador_id} tem {garantia_necessaria:.2f} tokens em garantia para ordem {ordem.id}")
            
            # Atualizar ordem
            ordem.status = 'aceito'
            ordem.cliente_id = cliente_id
            ordem.data_aceite = datetime.now()
            
            # Registrar na blockchain/auditoria
            # Aceitação registrada no histórico da ordem
            logging.info(f"Ordem {ordem.id} aceita com sucesso:")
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
            
            # FLUXO CORRIGIDO - Distribuição atomica de todos os valores
            
            # 1. Distribuir pagamento completo atomicamente (95% prestador + 5% admin + 15% devolução)
            sucesso_pagamento, msg = WalletService.distribute_service_payment(
                cliente_id,
                prestador_id,
                valor_servico,
                ordem.id
            )
            
            if not sucesso_pagamento:
                return TransactionResult(False, f"Erro ao distribuir pagamento: {msg}")
            
            # 2. Liberar TODA a garantia realmente bloqueada do prestador
            prestador_wallet = WalletService.get_user_wallet(prestador_id)
            
            # Calcular total real de tokens bloqueados em garantia para esta ordem
            from wallet_models import WalletTransaction
            total_bloqueado = db.session.query(
                db.func.sum(WalletTransaction.amount)
            ).filter(
                WalletTransaction.from_wallet_id == prestador_wallet.id,
                WalletTransaction.transaction_type == 'lock', 
                WalletTransaction.order_id == ordem_id,
                WalletTransaction.description.like('%Garantia%')
            ).scalar() or 0
            
            total_liberado = db.session.query(
                db.func.sum(WalletTransaction.amount)
            ).filter(
                WalletTransaction.from_wallet_id == prestador_wallet.id,
                WalletTransaction.transaction_type == 'unlock',
                WalletTransaction.order_id == ordem_id,
                WalletTransaction.description.like('%Garantia%')
            ).scalar() or 0
            
            garantia_restante = total_bloqueado - total_liberado
            
            if garantia_restante > 0:
                WalletService.release_tokens_guarantee(
                    prestador_wallet,
                    garantia_restante,
                    f'Liberação TOTAL da garantia - serviço concluído - OS #{ordem.id}',
                    ordem_id
                )
            
            logging.info(f"Pagamento concluído para ordem {ordem_id}:")
            logging.info(f"  Cliente pagou: {valor_servico:.2f} TC")
            logging.info(f"  Prestador recebeu: {valor_servico * 0.95:.2f} TC (95%)")
            logging.info(f"  Taxa plataforma para admin: {valor_servico * 0.05:.2f} TC (5%)")
            logging.info(f"  Taxa contestação devolvida ao cliente: {valor_servico * 0.15:.2f} TC (15%)")
            logging.info(f"  Garantia prestador liberada: {tax_calculation.guarantee_amount:.2f} TC")
            
            # 4. Atualizar ordem com valores financeiros
            ordem.status = 'finalizado'
            ordem.nota_cliente = nota_cliente
            ordem.comentario_avaliacao = comentario
            ordem.data_finalizacao = datetime.now()
            ordem.taxa_paga = tax_calculation.platform_fee  # Taxa da plataforma (5%)
            ordem.valor_recebido = tax_calculation.net_amount  # Valor líquido do prestador (95%)
            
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
                
                # Calcular penalidade (10% do valor)
                penalidade_prestador = tax_calculation.penalty_fee
                
                # Cobrar penalidade do prestador
                prestador = User.query.get(prestador_id)
                
                # Se ordem está aceita, transferir penalidade
                if ordem.status in ['aceito', 'em_andamento']:
                    # CORREÇÃO: transferir penalidade da garantia bloqueada para admin (owner_id=0)
                    admin_wallet = WalletService.get_admin_wallet()
                    sucesso_penalidade, mensagem_penalidade = WalletService.transfer_tokens_from_guarantee(
                        prestador_id,
                        admin_wallet.owner_id,  # 0 para admin, não admin_user.id
                        penalidade_prestador,
                        f'Penalidade por cancelamento - OS #{ordem.id}'
                    )
                    
                    if not sucesso_penalidade:
                        # Se falhou a transferência da penalidade, abortar cancelamento
                        return TransactionResult(False, f"Erro ao aplicar penalidade ao prestador: {mensagem_penalidade}")
                    
                    logging.info(f"Penalidade aplicada com sucesso: {penalidade_prestador:.2f} TC transferidos do prestador {prestador_id} para admin")
                    
                    # CORREÇÃO: Calcular garantia específica desta ordem usando configuração real
                    taxa_bloqueio_config = Configuracao.query.filter_by(chave='taxa_bloqueio_garantia').first()
                    if taxa_bloqueio_config and taxa_bloqueio_config.valor:
                        taxa_bloqueio = float(taxa_bloqueio_config.valor) / 100
                        garantia_real_desta_ordem = valor_servico * taxa_bloqueio
                    else:
                        # Fallback para cálculo padrão
                        garantia_real_desta_ordem = tax_calculation.guarantee_amount
                    
                    # Liberar o restante da garantia do prestador (apenas desta ordem)
                    tokens_restantes_garantia = garantia_real_desta_ordem - penalidade_prestador
                    if tokens_restantes_garantia > 0:
                        prestador_wallet = WalletService.get_user_wallet(prestador_id)
                        WalletService.release_tokens_guarantee(
                            prestador_wallet,
                            tokens_restantes_garantia,
                            f'Liberação parcial da garantia após penalidade - OS #{ordem.id}',
                            ordem.id
                        )
                        logging.info(f"Garantia restante liberada: {tokens_restantes_garantia:.2f} TC para prestador {prestador_id}")
                    else:
                        logging.info(f"Nenhuma garantia restante para liberar (penalidade consumiu toda a garantia)")
                    
                else:
                    # Se ordem não está aceita, liberar toda a garantia desta ordem sem penalidade
                    taxa_bloqueio_config = Configuracao.query.filter_by(chave='taxa_bloqueio_garantia').first()
                    if taxa_bloqueio_config and taxa_bloqueio_config.valor:
                        taxa_bloqueio = float(taxa_bloqueio_config.valor) / 100
                        garantia_total = valor_servico * taxa_bloqueio
                    else:
                        garantia_total = tax_calculation.guarantee_amount
                    
                    prestador_wallet = WalletService.get_user_wallet(prestador_id)
                    if garantia_total > 0:
                        WalletService.release_tokens_guarantee(
                            prestador_wallet,
                            garantia_total,
                            f'Liberação total - cancelamento sem penalidade - OS #{ordem.id}',
                            ordem.id
                        )
                        logging.info(f"Garantia total liberada: {garantia_total:.2f} TC para prestador {prestador_id} (sem penalidade)")
                
                # Se ordem foi aceita, liberar tudo do cliente
                if ordem.status == 'aceito' and ordem.cliente_id:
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
                    # Transferir para carteira admin (owner_id=0, não admin_user.id)
                    admin_wallet = WalletService.get_admin_wallet()
                    sucesso_penalidade, mensagem_penalidade = WalletService.transfer_tokens_from_guarantee(
                        cliente_id,
                        admin_wallet.owner_id,  # 0 para admin, não 1
                        penalidade_cliente,
                        f'Penalidade por cancelamento - OS #{ordem.id}'
                    )
                    
                    if not sucesso_penalidade:
                        # Se falhou a transferência da penalidade, abortar cancelamento
                        return TransactionResult(False, f"Erro ao aplicar penalidade: {mensagem_penalidade}")
                    
                    logging.info(f"Penalidade aplicada com sucesso: {penalidade_cliente:.2f} TC transferidos do cliente {cliente_id} para admin")
                    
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
                        logging.info(f"Tokens restantes liberados: {tokens_restantes:.2f} TC para cliente {cliente_id}")
                    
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
                # CORREÇÃO: Usar configuração real ao invés do cálculo teórico
                taxa_bloqueio_config = Configuracao.query.filter_by(chave='taxa_bloqueio_garantia').first()
                if taxa_bloqueio_config and taxa_bloqueio_config.valor:
                    taxa_bloqueio = float(taxa_bloqueio_config.valor) / 100
                    garantia_real_a_liberar = valor_servico * taxa_bloqueio
                else:
                    garantia_real_a_liberar = tax_calculation.guarantee_amount
                
                prestador_wallet = WalletService.get_user_wallet(ordem.prestador_id)
                WalletService.release_tokens_guarantee(
                    prestador_wallet,
                    garantia_real_a_liberar,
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
            
            # Calcular penalidade aplicada baseado no cenário
            penalty_applied = 0
            if cancelled_by == 'prestador':
                penalty_applied = tax_calculation.penalty_fee
            elif cancelled_by == 'cliente' and ordem.status == 'aceito':
                penalty_applied = tax_calculation.penalty_fee
            
            return TransactionResult(True, mensagem, {
                'ordem_id': ordem.id,
                'cancelled_by': cancelled_by,
                'penalty_applied': penalty_applied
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
                logging.warning(f"Nenhuma carteira de escrow encontrada para ordem {ordem_id} - usando sistema wallet_transactions")
                # Fallback: usar sistema de wallet_transactions para ordens sem escrow
                return cls._resolve_contestation_wallet_system(ordem_id, decisao, admin_id, motivo)
            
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
                        f'Taxa da plataforma - OS #{ordem_id}'
                    )
                
                # 3. Garantia volta para prestador
                escrow_garantia = escrow_map.get(EscrowType.GUARANTEE)
                if escrow_garantia:
                    sucesso, msg = EscrowService.release_escrow(
                        escrow_garantia,
                        prestador_wallet.wallet_address,
                        admin_id,
                        f'Devolução garantia - contestação resolvida a favor - OS #{ordem_id}'
                    )
                
                # 4. Taxa contestação vai para admin
                escrow_contestacao = escrow_map.get(EscrowType.CONTESTATION_FEE)
                if escrow_contestacao:
                    sucesso, msg = EscrowService.release_escrow(
                        escrow_contestacao,
                        admin_wallet.wallet_address,
                        admin_id,
                        f'Taxa contestação confiscada - cliente perdeu disputa - OS #{ordem_id}'
                    )
                
                resultado_msg = f"Contestação resolvida a favor do PRESTADOR. Pagamento liberado e taxa de contestação confiscada."
            
            # Atualizar ordem
            ordem.status = 'resolvido'
            ordem.resolucao_disputa = decisao
            ordem.motivo_resolucao = motivo
            ordem.admin_resolveu_id = admin_id
            ordem.data_resolucao = datetime.now()
            
            db.session.commit()
            
            logging.info(f"TransactionProcessor.process_contestation_resolution: Disputa {ordem_id} resolvida a favor do {decisao}")
            
            return TransactionResult(True, resultado_msg, {
                'ordem_id': ordem.id,
                'decisao': decisao,
                'admin_id': admin_id
            })
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"TransactionProcessor.process_contestation_resolution error: {e}")
            return TransactionResult(False, f"Erro interno: {str(e)}")
    
    @staticmethod
    def _resolve_contestation_wallet_system(ordem_id: int, decisao: str, admin_id: int, motivo: str) -> TransactionResult:
        """
        Resolve contestação usando sistema de wallet_transactions (fallback quando não há escrows)
        """
        try:
            from models import OrdemServico, Configuracao
            from services.wallet_service import WalletService
            
            ordem = OrdemServico.query.get(ordem_id)
            if not ordem:
                return TransactionResult(False, "Ordem não encontrada")
            
            valor_servico = float(ordem.valor)
            cliente_id = ordem.cliente_id
            prestador_id = ordem.prestador_id
            
            cliente_wallet = WalletService.get_user_wallet(cliente_id)
            prestador_wallet = WalletService.get_user_wallet(prestador_id)
            admin_wallet = WalletService.get_admin_wallet()
            
            if decisao == 'cliente':
                # Cliente ganha contestação
                
                # 1. Devolver todo o pagamento para o cliente (valor + taxa contestação)
                taxa_contestacao_config = Configuracao.query.filter_by(chave='taxa_contestacao').first()
                taxa_contestacao = float(taxa_contestacao_config.valor) / 100 if taxa_contestacao_config else 0.15
                valor_taxa_contestacao = valor_servico * taxa_contestacao
                total_devolver_cliente = valor_servico + valor_taxa_contestacao
                
                sucesso_cliente, msg_cliente = WalletService.release_tokens_guarantee(
                    cliente_wallet,
                    total_devolver_cliente,
                    f'Devolução total por ganhar contestação - OS #{ordem_id}',
                    ordem_id
                )
                
                if sucesso_cliente:
                    logging.info(f"Tokens {total_devolver_cliente} devolvidos para cliente {cliente_id} - ordem contestada ganha")
                
                # 2. Confiscar garantia do prestador como penalidade
                taxa_bloqueio_config = Configuracao.query.filter_by(chave='taxa_bloqueio_garantia').first()
                if taxa_bloqueio_config and taxa_bloqueio_config.valor:
                    taxa_bloqueio = float(taxa_bloqueio_config.valor) / 100
                    penalidade_prestador = valor_servico * taxa_bloqueio
                else:
                    penalidade_prestador = valor_servico * 0.15  # 15% fallback
                
                sucesso_penalidade, msg_penalidade = WalletService.transfer_tokens_from_guarantee(
                    prestador_id,
                    admin_wallet.owner_id,
                    penalidade_prestador,
                    f'Penalidade por contestação perdida - OS #{ordem_id}'
                )
                
                if sucesso_penalidade:
                    logging.info(f"Penalidade de {penalidade_prestador} tokens aplicada ao prestador")
                
                resultado_msg = f"Contestação resolvida a favor do CLIENTE. Prestador penalizado com {penalidade_prestador:.2f} TC."
                
            else:  # prestador ganha
                # Prestador ganha contestação - implementar se necessário
                resultado_msg = f"Contestação resolvida a favor do PRESTADOR."
            
            # Atualizar ordem
            ordem.status = 'resolvido'
            ordem.data_resolucao = datetime.now()
            db.session.commit()
            
            logging.info(f"TransactionProcessor: Contestação da ordem {ordem_id} resolvida a favor de {decisao}")
            
            return TransactionResult(True, resultado_msg, {
                'ordem_id': ordem.id,
                'decisao': decisao,
                'resolved_at': datetime.now()
            })
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"Erro ao resolver contestação (wallet system): {e}")
            return TransactionResult(False, f"Erro interno: {str(e)}")
    
    @staticmethod
    def process_token_sale(user_id: int, amount: float, admin_id: int = None) -> TransactionResult:
        """
        Processa venda de tokens de um usuário
        
        Args:
            user_id: ID do usuário vendendo tokens
            amount: Quantidade de tokens
            admin_id: ID do admin processando (opcional)
            
        Returns:
            TransactionResult: Resultado da operação
        """
        try:
            if amount <= 0 or amount > 10000:
                return TransactionResult(False, "Quantidade deve ser entre 1 e 10.000 tokens")
            
            user = User.query.get(user_id)
            if not user:
                return TransactionResult(False, "Usuário não encontrado")
            
            # Verificar saldo
            saldo_atual = WalletService.get_balance(user_id)
            if saldo_atual < amount:
                return TransactionResult(False, f"Saldo insuficiente. Disponível: {saldo_atual:.2f}")
            
            # Admin compra os tokens do usuário
            sucesso, mensagem = WalletService.buy_tokens_from_user(
                user_id,
                amount,
                f"Venda de {amount} tokens"
            )
            
            if sucesso:
                novo_saldo = WalletService.get_balance(user_id)
                logging.info(f"TransactionProcessor.process_token_sale: Usuário {user_id} vendeu {amount} tokens")
                
                return TransactionResult(
                    True,
                    f"{amount:.2f} tokens vendidos com sucesso!",
                    {
                        'amount_sold': amount,
                        'new_balance': novo_saldo,
                        'admin_balance': WalletService.get_admin_balance()
                    }
                )
            else:
                return TransactionResult(False, mensagem)
            
        except Exception as e:
            logging.error(f"TransactionProcessor.process_token_sale error: {e}")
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
    
    @staticmethod
    def mint_tokens_to_admin(amount: float, description: str = "Emissão inicial") -> TransactionResult:
        """
        Emite (cria) novos tokens diretamente para o admin
        
        Args:
            amount: Quantidade de tokens a emitir
            description: Descrição da emissão
            
        Returns:
            TransactionResult: Resultado da operação
        """
        try:
            if amount <= 0 or amount > 1000000:
                return TransactionResult(False, "Quantidade deve ser entre 1 e 1.000.000 tokens")
            
            # Emitir tokens para admin
            sucesso, mensagem = WalletService.mint_tokens_to_admin(amount, description)
            
            if sucesso:
                novo_saldo = WalletService.get_admin_balance()
                logging.info(f"TransactionProcessor.mint_tokens_to_admin: {amount} tokens emitidos para admin")
                
                return TransactionResult(
                    True,
                    f"{amount:.2f} tokens emitidos com sucesso!",
                    {
                        'amount_minted': amount,
                        'admin_balance': novo_saldo,
                        'description': description
                    }
                )
            else:
                return TransactionResult(False, mensagem)
            
        except Exception as e:
            logging.error(f"TransactionProcessor.mint_tokens_to_admin error: {e}")
            return TransactionResult(False, f"Erro interno: {str(e)}")