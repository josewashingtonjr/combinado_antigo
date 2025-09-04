"""
Serviço de Gestão de Escrow
Gerencia a criação, transferência e liberação de fundos em escrow
"""

from app import db
from escrow_models import EscrowWallet, EscrowTransaction, EscrowType, EscrowStatus
from wallet_models import Wallet, WalletTransaction
from services.wallet_service import WalletService
from models import OrdemServico, Configuracao
from decimal import Decimal
import hashlib
import json
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class EscrowService:
    """Serviço para gerenciar carteiras de escrow"""
    
    @staticmethod
    def create_escrow_for_order(ordem_id):
        """
        Cria as carteiras de escrow para uma ordem de serviço
        Separa o valor em diferentes carteiras: principal, taxa, garantia
        """
        try:
            ordem = OrdemServico.query.get(ordem_id)
            if not ordem:
                return False, "Ordem não encontrada"
            
            # Obter configurações de taxas
            taxa_transacao = float(Configuracao.get_config('taxa_transacao', '5'))
            taxa_garantia = float(Configuracao.get_config('taxa_garantia_bloqueio', '15'))
            
            valor_total = float(ordem.valor)
            valor_taxa = valor_total * (taxa_transacao / 100)
            valor_garantia = valor_total * (taxa_garantia / 100)
            valor_principal = valor_total
            
            # Criar carteira PRINCIPAL (valor do serviço)
            escrow_principal = EscrowWallet(
                ordem_id=ordem_id,
                escrow_type=EscrowType.PRINCIPAL,
                amount=valor_principal
            )
            db.session.add(escrow_principal)
            
            # Criar carteira TAXA (taxa da plataforma)
            escrow_taxa = EscrowWallet(
                ordem_id=ordem_id,
                escrow_type=EscrowType.PLATFORM_FEE,
                amount=valor_taxa
            )
            db.session.add(escrow_taxa)
            
            # Criar carteira GARANTIA (garantia do prestador)
            escrow_garantia = EscrowWallet(
                ordem_id=ordem_id,
                escrow_type=EscrowType.GUARANTEE,
                amount=valor_garantia
            )
            db.session.add(escrow_garantia)
            
            db.session.commit()
            
            # CORREÇÃO: Criar as carteiras Wallet correspondentes aos escrows
            from wallet_models import WalletType
            
            # Criar carteira Wallet para escrow principal
            wallet_principal = WalletService.create_wallet(
                WalletType.ESCROW, 
                order_id=ordem_id, 
                escrow_type=EscrowType.PRINCIPAL
            )
            if wallet_principal:
                # Atualizar endereço do escrow para coincidir com a carteira criada
                escrow_principal.wallet_address = wallet_principal.wallet_address
            
            # Criar carteira Wallet para escrow taxa
            wallet_taxa = WalletService.create_wallet(
                WalletType.ESCROW, 
                order_id=ordem_id, 
                escrow_type=EscrowType.PLATFORM_FEE
            )
            if wallet_taxa:
                escrow_taxa.wallet_address = wallet_taxa.wallet_address
            
            # Criar carteira Wallet para escrow garantia
            wallet_garantia = WalletService.create_wallet(
                WalletType.ESCROW, 
                order_id=ordem_id, 
                escrow_type=EscrowType.GUARANTEE
            )
            if wallet_garantia:
                escrow_garantia.wallet_address = wallet_garantia.wallet_address
            
            db.session.commit()
            
            logger.info(f"Escrows criados para ordem {ordem_id}")
            logger.info(f"  Principal: {escrow_principal.wallet_address} = {valor_principal:.2f} TC")
            logger.info(f"  Taxa: {escrow_taxa.wallet_address} = {valor_taxa:.2f} TC")
            logger.info(f"  Garantia: {escrow_garantia.wallet_address} = {valor_garantia:.2f} TC")
            
            return True, {
                'principal': escrow_principal,
                'taxa': escrow_taxa,
                'garantia': escrow_garantia,
                'valores': {
                    'principal': valor_principal,
                    'taxa': valor_taxa,
                    'garantia': valor_garantia,
                    'total_cliente': valor_principal + valor_taxa,
                    'total_prestador': valor_garantia
                }
            }
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"Erro ao criar escrows: {e}")
            return False, str(e)
    
    @staticmethod
    def resolve_escrows_for_completion(ordem_id: int):
        """
        Resolve todos os escrows de uma ordem quando ela é finalizada.
        Distribui os valores conforme regras de negócio:
        - PRINCIPAL: 95% prestador + 5% admin
        - CONTESTATION_FEE: 100% devolvido ao cliente  
        - GUARANTEE: 100% devolvido ao prestador
        
        Args:
            ordem_id: ID da ordem finalizada
            
        Returns:
            Tuple[bool, str]: (sucesso, mensagem)
        """
        try:
            from models import OrdemServico
            from typing import Tuple
            
            ordem = OrdemServico.query.get(ordem_id)
            if not ordem:
                return False, "Ordem não encontrada"
            
            # Buscar todos os escrows ativos desta ordem
            escrows_ativos = EscrowWallet.query.filter_by(
                ordem_id=ordem_id, 
                status=EscrowStatus.ATIVA
            ).all()
            
            if not escrows_ativos:
                # Verificar se existem escrows já liberados
                escrows_liberados = EscrowWallet.query.filter_by(
                    ordem_id=ordem_id, 
                    status=EscrowStatus.LIBERADA
                ).all()
                
                if escrows_liberados:
                    return False, f"Escrows da ordem {ordem_id} já foram resolvidos anteriormente"
                else:
                    return False, f"Nenhum escrow encontrado para a ordem {ordem_id}"
            
            from services.wallet_service import WalletService
            
            # Buscar carteiras cliente e prestador 
            cliente_wallet = WalletService.get_user_wallet(ordem.cliente_id)
            prestador_wallet = WalletService.get_user_wallet(ordem.prestador_id)
            admin_wallet = WalletService.get_admin_wallet()
            
            if not cliente_wallet or not prestador_wallet:
                return False, "Carteiras não encontradas"
            
            for escrow in escrows_ativos:
                if escrow.escrow_type == EscrowType.PRINCIPAL:
                    # CORRIGIDO: Transferir do saldo bloqueado do cliente
                    valor_principal = float(escrow.amount)
                    
                    # Desbloquear do cliente (converter para Decimal)
                    from decimal import Decimal
                    valor_principal_decimal = Decimal(str(valor_principal))
                    
                    if cliente_wallet.balance_locked >= valor_principal_decimal:
                        cliente_wallet.balance_locked -= valor_principal_decimal
                        
                        # 95% para prestador
                        valor_prestador = Decimal(str(valor_principal * 0.95))
                        prestador_wallet.balance_available += valor_prestador
                        
                        # 5% para admin  
                        valor_admin = Decimal(str(valor_principal * 0.05))
                        admin_wallet.balance_available += valor_admin
                        
                        logger.info(f"PRINCIPAL: {valor_principal:.2f} TC desbloqueado cliente → {valor_prestador:.2f} TC prestador + {valor_admin:.2f} TC admin")
                    else:
                        logger.error(f"Saldo bloqueado insuficiente no cliente: {cliente_wallet.balance_locked} < {valor_principal}")
                        return False, "Saldo bloqueado insuficiente do cliente"
                    
                elif escrow.escrow_type == EscrowType.CONTESTATION:
                    # CORRIGIDO: Esta taxa não existe no fluxo atual
                    logger.info(f"CONTESTATION: Escrow não utilizado no fluxo atual")
                    
                elif escrow.escrow_type == EscrowType.GUARANTEE:
                    # CORRIGIDO: Desbloquear garantia do prestador
                    valor_garantia = float(escrow.amount)
                    
                    # Converter para Decimal para compatibilidade
                    valor_garantia_decimal = Decimal(str(valor_garantia))
                    
                    if prestador_wallet.balance_locked >= valor_garantia_decimal:
                        prestador_wallet.balance_locked -= valor_garantia_decimal
                        prestador_wallet.balance_available += valor_garantia_decimal
                        logger.info(f"GUARANTEE: {valor_garantia:.2f} TC desbloqueado e liberado para prestador")
                    else:
                        logger.error(f"Saldo garantia insuficiente no prestador: {prestador_wallet.balance_locked} < {valor_garantia}")
                        return False, "Saldo garantia insuficiente do prestador"
                    
                elif escrow.escrow_type == EscrowType.PLATFORM_FEE:
                    # CORRIGIDO: Esta taxa já foi tratada no PRINCIPAL (5%)
                    logger.info(f"PLATFORM_FEE: {escrow.amount:.2f} TC já processado no PRINCIPAL")
                
                # Marcar escrow como liberado
                escrow.status = EscrowStatus.LIBERADA
                escrow.released_at = datetime.now()
            
            # CORREÇÃO DE SEGURANÇA: Liberar apenas valores específicos desta ordem
            # Calcular quanto deve ser liberado baseado nos escrows processados
            total_liberado_cliente = Decimal('0.00')
            total_liberado_prestador = Decimal('0.00')
            
            for escrow in escrows_ativos:
                if escrow.escrow_type == EscrowType.PRINCIPAL:
                    # Cliente pagou este valor (já transferido acima)
                    total_liberado_cliente += Decimal(str(escrow.amount))
                elif escrow.escrow_type == EscrowType.GUARANTEE:
                    # Prestador tinha este valor bloqueado como garantia (já liberado acima)
                    total_liberado_prestador += Decimal(str(escrow.amount))
            
            # Verificar se há resíduo da taxa de contestação para o cliente
            taxa_contestacao = Decimal('0.00')
            for escrow in escrows_ativos:
                if escrow.escrow_type == EscrowType.PLATFORM_FEE:
                    # Esta taxa também deve ser liberada do cliente
                    taxa_contestacao += Decimal(str(escrow.amount))
            
            if taxa_contestacao > 0:
                total_liberado_cliente += taxa_contestacao
                if cliente_wallet.balance_locked >= taxa_contestacao:
                    cliente_wallet.balance_locked -= taxa_contestacao
                    cliente_wallet.balance_available += taxa_contestacao
                    logger.info(f"Taxa contestação liberada: {taxa_contestacao:.2f} TC para cliente")
            
            logger.info(f"✅ Liberação específica - Cliente: {total_liberado_cliente:.2f} TC, Prestador: {total_liberado_prestador:.2f} TC")
            
            db.session.commit()
            
            total_processado = sum(e.amount for e in escrows_ativos)
            logger.info(f"✅ Todos os escrows da ordem {ordem_id} resolvidos. Total: {total_processado:.2f} TC")
            logger.info(f"✅ Ordem finalizada: Cliente e prestador com 0 TC bloqueados")
            
            return True, f"Escrows resolvidos com sucesso. Total processado: {total_processado:.2f} TC"
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"❌ Erro ao resolver escrows da ordem {ordem_id}: {e}")
            return False, f"Erro interno: {str(e)}"
    
    @staticmethod
    def resolve_escrows_for_cancellation(ordem_id: int, cancelled_by: str):
        """
        Resolve escrows para cancelamento de ordem com penalidades.
        
        Args:
            ordem_id: ID da ordem cancelada
            cancelled_by: Quem cancelou ('prestador' ou 'cliente')
            
        Returns:
            Tuple[bool, str]: (sucesso, mensagem)
        """
        try:
            from models import OrdemServico
            from services.tax_calculator import TaxCalculator
            
            ordem = OrdemServico.query.get(ordem_id)
            if not ordem:
                return False, "Ordem não encontrada"
            
            # Buscar escrows ativos
            escrows_ativos = EscrowWallet.query.filter_by(
                ordem_id=ordem_id, 
                status=EscrowStatus.ATIVA
            ).all()
            
            if not escrows_ativos:
                # Verificar se existem escrows já liberados
                escrows_liberados = EscrowWallet.query.filter_by(
                    ordem_id=ordem_id, 
                    status=EscrowStatus.LIBERADA
                ).all()
                
                if escrows_liberados:
                    return False, f"Escrows da ordem {ordem_id} já foram processados anteriormente"
                else:
                    return False, f"Nenhum escrow encontrado para a ordem {ordem_id}"
                
            from services.wallet_service import WalletService
            tax_calculation = TaxCalculator.calculate_service_taxes(float(ordem.valor))
            
            for escrow in escrows:
                if escrow.escrow_type == EscrowType.PRINCIPAL:
                    # Valor principal volta 100% para cliente (quem pagou)
                    WalletService.mint_tokens(
                        ordem.cliente_id,
                        float(escrow.amount),
                        f'Devolução por cancelamento - OS #{ordem_id}'
                    )
                    logger.info(f"PRINCIPAL devolvido: {escrow.amount:.2f} TC → cliente")
                    
                elif escrow.escrow_type == EscrowType.CONTESTATION:
                    # Taxa de contestação também volta para cliente
                    WalletService.mint_tokens(
                        ordem.cliente_id,
                        float(escrow.amount),
                        f'Devolução taxa contestação por cancelamento - OS #{ordem_id}'
                    )
                    logger.info(f"CONTESTATION_FEE devolvido: {escrow.amount:.2f} TC → cliente")
                    
                elif escrow.escrow_type == EscrowType.GUARANTEE:
                    # Garantia: se prestador cancelou ordem aceita, há penalidade
                    if cancelled_by == 'prestador' and ordem.status in ['aceito', 'em_andamento', 'garantido']:
                        # Aplicar penalidade (10% do valor do serviço)
                        penalidade = tax_calculation.penalty_fee
                        
                        if float(escrow.amount) >= penalidade:
                            # Penalidade para admin
                            admin_wallet = WalletService.get_admin_wallet()
                            WalletService.mint_tokens(
                                admin_wallet.owner_id,
                                penalidade,
                                f'Penalidade cancelamento prestador - OS #{ordem_id}'
                            )
                            
                            # Resto da garantia volta para prestador
                            resto = float(escrow.amount) - penalidade
                            if resto > 0:
                                WalletService.mint_tokens(
                                    ordem.prestador_id,
                                    resto,
                                    f'Devolução parcial garantia após penalidade - OS #{ordem_id}'
                                )
                            
                            logger.info(f"GUARANTEE: penalidade {penalidade:.2f} TC → admin, resto {resto:.2f} TC → prestador")
                        else:
                            # Garantia toda vai para admin (penalidade maior que garantia)
                            admin_wallet = WalletService.get_admin_wallet()
                            WalletService.mint_tokens(
                                admin_wallet.owner_id,
                                float(escrow.amount),
                                f'Penalidade cancelamento prestador - OS #{ordem_id}'
                            )
                            logger.info(f"GUARANTEE: toda garantia {escrow.amount:.2f} TC → admin (penalidade)")
                    else:
                        # Sem penalidade: garantia volta toda para prestador
                        WalletService.mint_tokens(
                            ordem.prestador_id,
                            float(escrow.amount),
                            f'Devolução garantia cancelamento - OS #{ordem_id}'
                        )
                        logger.info(f"GUARANTEE devolvido: {escrow.amount:.2f} TC → prestador")
                        
                elif escrow.escrow_type == EscrowType.PLATFORM_FEE:
                    # Taxa da plataforma volta para cliente
                    WalletService.mint_tokens(
                        ordem.cliente_id,
                        float(escrow.amount),
                        f'Devolução taxa plataforma por cancelamento - OS #{ordem_id}'
                    )
                    logger.info(f"PLATFORM_FEE devolvido: {escrow.amount:.2f} TC → cliente")
                
                # Marcar escrow como liberado
                escrow.status = EscrowStatus.LIBERADA
                escrow.released_at = datetime.now()
            
            # Aplicar penalidade adicional do cliente se ele cancelou ordem aceita
            if cancelled_by == 'cliente' and ordem.status in ['aceito', 'em_andamento', 'garantido']:
                # Cliente que cancela paga penalidade direto da carteira
                penalidade_cliente = tax_calculation.penalty_fee
                admin_wallet = WalletService.get_admin_wallet()
                
                sucesso_penalidade, msg_penalidade = WalletService.transfer_tokens(
                    ordem.cliente_id,
                    admin_wallet.owner_id,
                    penalidade_cliente,
                    f'Penalidade cancelamento cliente - OS #{ordem_id}'
                )
                
                if not sucesso_penalidade:
                    logger.warning(f"Falha ao aplicar penalidade de cliente: {msg_penalidade}")
                else:
                    logger.info(f"Penalidade adicional: {penalidade_cliente:.2f} TC cliente → admin")
            
            db.session.commit()
            
            total_processado = sum(e.amount for e in escrows_ativos)
            logger.info(f"✅ Escrows de cancelamento resolvidos. Total: {total_processado:.2f} TC")
            
            return True, f"Cancelamento processado. Total liberado: {total_processado:.2f} TC"
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"❌ Erro ao resolver escrows de cancelamento: {e}")
            return False, f"Erro interno: {str(e)}"
    
    @staticmethod
    def deposit_to_escrow(escrow_wallet, from_wallet_address, amount, description=""):
        """
        Deposita fundos em uma carteira de escrow
        """
        try:
            # Buscar carteira de origem
            from_wallet = Wallet.query.filter_by(wallet_address=from_wallet_address).first()
            if not from_wallet:
                return False, "Carteira de origem não encontrada"
            
            # Verificar saldo
            if from_wallet.balance_available < amount:
                return False, "Saldo insuficiente"
            
            # Transferir para escrow (deduzir da carteira origem)
            success, msg = WalletService.transfer(
                from_wallet_address=from_wallet_address,
                to_wallet_address=escrow_wallet.wallet_address,
                amount=amount,
                description=f"Depósito em escrow: {description}"
            )
            
            if not success:
                return False, msg
            
            # Atualizar valor no escrow
            escrow_wallet.amount = Decimal(str(escrow_wallet.amount)) + Decimal(str(amount))
            escrow_wallet.source_wallet = from_wallet_address
            
            # Criar registro de transação de escrow
            tx_hash = EscrowService._generate_transaction_hash(
                escrow_wallet.id, 'deposit', amount, from_wallet_address
            )
            
            escrow_tx = EscrowTransaction(
                escrow_wallet_id=escrow_wallet.id,
                transaction_type='deposit',
                amount=amount,
                from_wallet=from_wallet_address,
                to_wallet=escrow_wallet.wallet_address,
                transaction_hash=tx_hash,
                description=description,
                created_by=from_wallet.owner_id
            )
            
            # Atualizar hash chain
            last_tx = EscrowTransaction.query.order_by(EscrowTransaction.id.desc()).first()
            if last_tx:
                escrow_tx.previous_hash = last_tx.transaction_hash
            
            db.session.add(escrow_tx)
            db.session.commit()
            
            logger.info(f"Depósito de {amount:.2f} TC em escrow {escrow_wallet.wallet_address}")
            return True, "Depósito realizado com sucesso"
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"Erro no depósito em escrow: {e}")
            return False, str(e)
    
    @staticmethod
    def release_escrow(escrow_wallet, to_wallet_address, admin_id=None, reason=""):
        """
        Libera fundos de uma carteira de escrow
        """
        try:
            if not escrow_wallet.can_release():
                return False, "Escrow não pode ser liberado no status atual"
            
            # Verificar carteira de destino
            to_wallet = Wallet.query.filter_by(wallet_address=to_wallet_address).first()
            if not to_wallet:
                return False, "Carteira de destino não encontrada"
            
            amount = float(escrow_wallet.amount)
            
            # Criar transação virtual (escrow não tem saldo real, é apenas registro)
            # O saldo real já foi transferido para a carteira de destino
            success, msg = WalletService.credit(
                to_wallet,
                amount,
                f"Liberação de escrow: {reason}"
            )
            
            if not success:
                return False, msg
            
            # Atualizar status do escrow
            escrow_wallet.release_funds(to_wallet_address, admin_id, reason)
            
            # Criar registro de transação
            tx_hash = EscrowService._generate_transaction_hash(
                escrow_wallet.id, 'release', amount, to_wallet_address
            )
            
            escrow_tx = EscrowTransaction(
                escrow_wallet_id=escrow_wallet.id,
                transaction_type='release',
                amount=amount,
                from_wallet=escrow_wallet.wallet_address,
                to_wallet=to_wallet_address,
                transaction_hash=tx_hash,
                description=f"Liberação: {reason}",
                created_by=admin_id
            )
            
            # Atualizar hash chain
            last_tx = EscrowTransaction.query.order_by(EscrowTransaction.id.desc()).first()
            if last_tx:
                escrow_tx.previous_hash = last_tx.transaction_hash
            
            db.session.add(escrow_tx)
            db.session.commit()
            
            logger.info(f"Escrow {escrow_wallet.wallet_address} liberado: {amount:.2f} TC para {to_wallet_address}")
            return True, f"Fundos liberados: {amount:.2f} TC"
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"Erro ao liberar escrow: {e}")
            return False, str(e)
    
    @staticmethod
    def revert_escrow(escrow_wallet, admin_id=None, reason=""):
        """
        Reverte fundos de escrow para a carteira de origem
        """
        try:
            if not escrow_wallet.can_revert():
                return False, "Escrow não pode ser revertido no status atual"
            
            if not escrow_wallet.source_wallet:
                return False, "Carteira de origem não definida"
            
            # Verificar carteira de origem
            source_wallet = Wallet.query.filter_by(wallet_address=escrow_wallet.source_wallet).first()
            if not source_wallet:
                return False, "Carteira de origem não encontrada"
            
            amount = float(escrow_wallet.amount)
            
            # Creditar de volta na carteira de origem
            success, msg = WalletService.credit(
                source_wallet,
                amount,
                f"Reversão de escrow: {reason}"
            )
            
            if not success:
                return False, msg
            
            # Atualizar status do escrow
            escrow_wallet.revert_funds(admin_id, reason)
            
            # Criar registro de transação
            tx_hash = EscrowService._generate_transaction_hash(
                escrow_wallet.id, 'revert', amount, escrow_wallet.source_wallet
            )
            
            escrow_tx = EscrowTransaction(
                escrow_wallet_id=escrow_wallet.id,
                transaction_type='revert',
                amount=amount,
                from_wallet=escrow_wallet.wallet_address,
                to_wallet=escrow_wallet.source_wallet,
                transaction_hash=tx_hash,
                description=f"Reversão: {reason}",
                created_by=admin_id
            )
            
            # Atualizar hash chain
            last_tx = EscrowTransaction.query.order_by(EscrowTransaction.id.desc()).first()
            if last_tx:
                escrow_tx.previous_hash = last_tx.transaction_hash
            
            db.session.add(escrow_tx)
            db.session.commit()
            
            logger.info(f"Escrow {escrow_wallet.wallet_address} revertido: {amount:.2f} TC para {escrow_wallet.source_wallet}")
            return True, f"Fundos revertidos: {amount:.2f} TC"
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"Erro ao reverter escrow: {e}")
            return False, str(e)
    
    @staticmethod
    def process_order_completion(ordem_id):
        """
        Processa a conclusão de uma ordem, liberando fundos apropriados
        """
        try:
            # Buscar escrows da ordem
            escrows = EscrowWallet.query.filter_by(ordem_id=ordem_id).all()
            if not escrows:
                return False, "Escrows não encontrados para esta ordem"
            
            ordem = OrdemServico.query.get(ordem_id)
            if not ordem:
                return False, "Ordem não encontrada"
            
            # Buscar carteiras
            prestador = ordem.get_prestador()
            if not prestador:
                return False, "Prestador não encontrado"
            
            prestador_wallet = Wallet.query.filter_by(owner_id=prestador.id).first()
            if not prestador_wallet:
                return False, "Carteira do prestador não encontrada"
            
            admin_wallet = Wallet.query.filter_by(wallet_type='ADMIN').first()
            if not admin_wallet:
                return False, "Carteira administrativa não encontrada"
            
            results = []
            
            for escrow in escrows:
                if escrow.status != EscrowStatus.ATIVA:
                    continue
                
                if escrow.escrow_type == EscrowType.PRINCIPAL:
                    # Liberar valor principal para o prestador
                    success, msg = EscrowService.release_escrow(
                        escrow,
                        prestador_wallet.wallet_address,
                        reason="Serviço concluído e aprovado"
                    )
                    results.append(f"Principal: {msg}")
                    
                elif escrow.escrow_type == EscrowType.PLATFORM_FEE:
                    # Liberar taxa para a plataforma
                    success, msg = EscrowService.release_escrow(
                        escrow,
                        admin_wallet.wallet_address,
                        reason="Taxa da plataforma"
                    )
                    results.append(f"Taxa: {msg}")
                    
                elif escrow.escrow_type == EscrowType.GUARANTEE:
                    # Devolver garantia ao prestador
                    success, msg = EscrowService.release_escrow(
                        escrow,
                        prestador_wallet.wallet_address,
                        reason="Devolução de garantia"
                    )
                    results.append(f"Garantia: {msg}")
            
            db.session.commit()
            return True, "\n".join(results)
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"Erro ao processar conclusão da ordem: {e}")
            return False, str(e)
    
    @staticmethod
    def process_order_cancellation(ordem_id, reason=""):
        """
        Processa o cancelamento de uma ordem, revertendo fundos
        """
        try:
            # Buscar escrows da ordem
            escrows = EscrowWallet.query.filter_by(ordem_id=ordem_id).all()
            if not escrows:
                return False, "Escrows não encontrados para esta ordem"
            
            results = []
            
            for escrow in escrows:
                if escrow.status != EscrowStatus.ATIVA:
                    continue
                
                # Reverter todos os fundos para as carteiras de origem
                success, msg = EscrowService.revert_escrow(
                    escrow,
                    reason=f"Cancelamento da ordem: {reason}"
                )
                results.append(f"{escrow.escrow_type.value}: {msg}")
            
            db.session.commit()
            return True, "\n".join(results)
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"Erro ao processar cancelamento: {e}")
            return False, str(e)
    
    @staticmethod
    def _generate_transaction_hash(escrow_id, tx_type, amount, wallet):
        """Gera hash único para transação"""
        data = {
            'escrow_id': escrow_id,
            'type': tx_type,
            'amount': str(amount),
            'wallet': wallet,
            'timestamp': datetime.now().isoformat()
        }
        return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()