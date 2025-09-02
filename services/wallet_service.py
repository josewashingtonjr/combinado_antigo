"""
Serviço de gerenciamento de carteiras digitais
Implementa operações atômicas e rastreáveis entre carteiras
"""

from decimal import Decimal
from datetime import datetime
import logging
from typing import Optional, Tuple, List
import hashlib

from app import db
from wallet_models import Wallet, WalletTransaction, WalletType, EscrowType


class WalletService:
    """Serviço para operações com carteiras digitais"""
    
    @staticmethod
    def create_wallet(wallet_type: WalletType, owner_id: int = None, 
                     cpf: str = None, order_id: int = None, 
                     escrow_type: EscrowType = None) -> Optional[Wallet]:
        """
        Cria uma nova carteira baseada no tipo
        
        Args:
            wallet_type: Tipo da carteira (USER, ADMIN, ESCROW, SYSTEM)
            owner_id: ID do proprietário (usuário ou admin)
            cpf: CPF para carteiras de usuário
            order_id: ID da ordem para carteiras de escrow
            escrow_type: Tipo de escrow para carteiras de escrow
        
        Returns:
            Wallet criada ou None se houver erro
        """
        try:
            if wallet_type == WalletType.USER:
                if not cpf:
                    raise ValueError("CPF é obrigatório para carteira de usuário")
                wallet = Wallet.create_user_wallet(owner_id, cpf)
                
            elif wallet_type == WalletType.ADMIN:
                wallet = Wallet.create_admin_wallet(owner_id)
                
            elif wallet_type == WalletType.ESCROW:
                if not order_id or not escrow_type:
                    raise ValueError("order_id e escrow_type são obrigatórios para carteira de escrow")
                wallet = Wallet.create_escrow_wallet(order_id, escrow_type)
                
            elif wallet_type == WalletType.SYSTEM:
                wallet = Wallet(
                    wallet_address=Wallet.generate_wallet_address(WalletType.SYSTEM, f"FEES-{datetime.now().year}"),
                    wallet_type=WalletType.SYSTEM
                )
            else:
                raise ValueError(f"Tipo de carteira inválido: {wallet_type}")
            
            db.session.add(wallet)
            db.session.commit()
            
            logging.info(f"Carteira criada: {wallet.wallet_address}")
            return wallet
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"Erro ao criar carteira: {e}")
            return None
    
    @staticmethod
    def get_wallet(wallet_address: str) -> Optional[Wallet]:
        """Busca carteira pelo endereço"""
        return Wallet.query.filter_by(wallet_address=wallet_address).first()
    
    @staticmethod
    def get_user_wallet(user_id: int) -> Optional[Wallet]:
        """Busca carteira de um usuário"""
        return Wallet.query.filter_by(
            wallet_type=WalletType.USER,
            owner_id=user_id
        ).first()
    
    @staticmethod
    def get_admin_wallet() -> Optional[Wallet]:
        """Busca carteira administrativa principal"""
        return Wallet.query.filter_by(
            wallet_type=WalletType.ADMIN
        ).first()
    
    @staticmethod
    def get_escrow_wallets(order_id: int) -> List[Wallet]:
        """Busca todas as carteiras de escrow de uma ordem"""
        return Wallet.query.filter_by(
            wallet_type=WalletType.ESCROW,
            order_id=order_id
        ).all()
    
    @staticmethod
    def mint_tokens(admin_wallet: Wallet, amount: float, description: str = "Token emission") -> Tuple[bool, str]:
        """
        Cria (mint) novos tokens na carteira administrativa
        
        Args:
            admin_wallet: Carteira administrativa
            amount: Quantidade de tokens a criar
            description: Descrição da operação
        
        Returns:
            Tupla (sucesso, mensagem)
        """
        try:
            if admin_wallet.wallet_type != WalletType.ADMIN:
                return False, "Apenas carteiras administrativas podem criar tokens"
            
            amount = Decimal(str(amount))
            
            # Criar transação de mint (sem carteira de origem)
            transaction = WalletTransaction(
                from_wallet_id=None,  # Mint não tem origem
                to_wallet_id=admin_wallet.id,
                amount=amount,
                description=description,
                transaction_type='mint'
            )
            
            # Atualizar saldo da carteira
            admin_wallet.balance_available += amount
            
            # Confirmar transação
            transaction.confirm()
            
            db.session.add(transaction)
            db.session.commit()
            
            logging.info(f"Tokens criados: {amount} TC na carteira {admin_wallet.wallet_address}")
            return True, f"{amount} tokens criados com sucesso"
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"Erro ao criar tokens: {e}")
            return False, str(e)
    
    @staticmethod
    def transfer(from_wallet: Wallet, to_wallet: Wallet, amount: float, 
                description: str = "", order_id: int = None) -> Tuple[bool, str]:
        """
        Transfere tokens entre carteiras
        
        Args:
            from_wallet: Carteira de origem
            to_wallet: Carteira de destino
            amount: Quantidade a transferir
            description: Descrição da transação
            order_id: ID da ordem relacionada (opcional)
        
        Returns:
            Tupla (sucesso, mensagem)
        """
        try:
            amount = Decimal(str(amount))
            
            # Validar saldo
            if not from_wallet.can_spend(amount):
                return False, f"Saldo insuficiente. Disponível: {from_wallet.balance_available}"
            
            # Buscar última transação para hash chain
            last_transaction = WalletTransaction.query.filter_by(
                status='confirmed'
            ).order_by(WalletTransaction.id.desc()).first()
            
            previous_hash = last_transaction.transaction_hash if last_transaction else 'GENESIS'
            
            # Criar transação
            transaction = WalletTransaction(
                from_wallet_id=from_wallet.id,
                to_wallet_id=to_wallet.id,
                amount=amount,
                description=description,
                transaction_type='transfer',
                previous_hash=previous_hash,
                order_id=order_id
            )
            
            # Atualizar saldos atomicamente
            from_wallet.balance_available -= amount
            to_wallet.balance_available += amount
            
            # Confirmar transação
            transaction.confirm()
            
            db.session.add(transaction)
            db.session.commit()
            
            logging.info(f"Transferência: {amount} TC de {from_wallet.wallet_address} para {to_wallet.wallet_address}")
            return True, f"Transferência de {amount} tokens realizada com sucesso"
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"Erro na transferência: {e}")
            return False, str(e)
    
    @staticmethod
    def lock_funds(wallet: Wallet, amount: float, description: str = "") -> Tuple[bool, str]:
        """
        Bloqueia fundos em uma carteira (para escrow)
        
        Args:
            wallet: Carteira onde bloquear fundos
            amount: Quantidade a bloquear
            description: Descrição do bloqueio
        
        Returns:
            Tupla (sucesso, mensagem)
        """
        try:
            amount = Decimal(str(amount))
            
            if wallet.lock_balance(amount):
                # Registrar transação de bloqueio
                transaction = WalletTransaction(
                    from_wallet_id=wallet.id,
                    to_wallet_id=wallet.id,  # Mesma carteira
                    amount=amount,
                    description=f"LOCK: {description}",
                    transaction_type='lock'
                )
                transaction.confirm()
                
                db.session.add(transaction)
                db.session.commit()
                
                logging.info(f"Fundos bloqueados: {amount} TC na carteira {wallet.wallet_address}")
                return True, f"{amount} tokens bloqueados com sucesso"
            else:
                return False, "Saldo insuficiente para bloquear"
                
        except Exception as e:
            db.session.rollback()
            logging.error(f"Erro ao bloquear fundos: {e}")
            return False, str(e)
    
    @staticmethod
    def unlock_funds(wallet: Wallet, amount: float, description: str = "") -> Tuple[bool, str]:
        """
        Desbloqueia fundos em uma carteira
        
        Args:
            wallet: Carteira onde desbloquear fundos
            amount: Quantidade a desbloquear
            description: Descrição do desbloqueio
        
        Returns:
            Tupla (sucesso, mensagem)
        """
        try:
            amount = Decimal(str(amount))
            
            if wallet.unlock_balance(amount):
                # Registrar transação de desbloqueio
                transaction = WalletTransaction(
                    from_wallet_id=wallet.id,
                    to_wallet_id=wallet.id,  # Mesma carteira
                    amount=amount,
                    description=f"UNLOCK: {description}",
                    transaction_type='unlock'
                )
                transaction.confirm()
                
                db.session.add(transaction)
                db.session.commit()
                
                logging.info(f"Fundos desbloqueados: {amount} TC na carteira {wallet.wallet_address}")
                return True, f"{amount} tokens desbloqueados com sucesso"
            else:
                return False, "Saldo bloqueado insuficiente"
                
        except Exception as e:
            db.session.rollback()
            logging.error(f"Erro ao desbloquear fundos: {e}")
            return False, str(e)
    
    @staticmethod
    def transfer_from_locked(from_wallet: Wallet, to_wallet: Wallet, amount: float,
                           description: str = "", order_id: int = None) -> Tuple[bool, str]:
        """
        Transfere tokens do saldo bloqueado (escrow) para outra carteira
        
        Args:
            from_wallet: Carteira de origem (com fundos bloqueados)
            to_wallet: Carteira de destino
            amount: Quantidade a transferir
            description: Descrição da transação
            order_id: ID da ordem relacionada
        
        Returns:
            Tupla (sucesso, mensagem)
        """
        try:
            amount = Decimal(str(amount))
            
            # Validar saldo bloqueado
            if from_wallet.balance_locked < amount:
                return False, f"Saldo bloqueado insuficiente. Disponível: {from_wallet.balance_locked}"
            
            # Criar transação
            transaction = WalletTransaction(
                from_wallet_id=from_wallet.id,
                to_wallet_id=to_wallet.id,
                amount=amount,
                description=f"ESCROW RELEASE: {description}",
                transaction_type='escrow_release',
                order_id=order_id
            )
            
            # Atualizar saldos atomicamente
            from_wallet.balance_locked -= amount
            to_wallet.balance_available += amount
            
            # Confirmar transação
            transaction.confirm()
            
            db.session.add(transaction)
            db.session.commit()
            
            logging.info(f"Transferência de escrow: {amount} TC de {from_wallet.wallet_address} para {to_wallet.wallet_address}")
            return True, f"Transferência de escrow de {amount} tokens realizada"
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"Erro na transferência de escrow: {e}")
            return False, str(e)
    
    @staticmethod
    def get_wallet_history(wallet: Wallet, limit: int = 50) -> List[WalletTransaction]:
        """
        Obtém histórico de transações de uma carteira
        
        Args:
            wallet: Carteira para consultar
            limit: Limite de transações a retornar
        
        Returns:
            Lista de transações
        """
        from sqlalchemy import or_
        
        return WalletTransaction.query.filter(
            or_(
                WalletTransaction.from_wallet_id == wallet.id,
                WalletTransaction.to_wallet_id == wallet.id
            )
        ).order_by(WalletTransaction.created_at.desc()).limit(limit).all()
    
    @staticmethod
    def burn_tokens(admin_wallet: Wallet, amount: float, description: str = "Token burn") -> Tuple[bool, str]:
        """
        Queima (burn) tokens da carteira administrativa
        
        Args:
            admin_wallet: Carteira administrativa
            amount: Quantidade de tokens a queimar
            description: Descrição da operação
        
        Returns:
            Tupla (sucesso, mensagem)
        """
        try:
            if admin_wallet.wallet_type != WalletType.ADMIN:
                return False, "Apenas carteiras administrativas podem queimar tokens"
            
            amount = Decimal(str(amount))
            
            if not admin_wallet.can_spend(amount):
                return False, f"Saldo insuficiente para queimar. Disponível: {admin_wallet.balance_available}"
            
            # Criar transação de burn (sem carteira de destino)
            transaction = WalletTransaction(
                from_wallet_id=admin_wallet.id,
                to_wallet_id=None,  # Burn não tem destino
                amount=amount,
                description=description,
                transaction_type='burn'
            )
            
            # Atualizar saldo da carteira
            admin_wallet.balance_available -= amount
            
            # Confirmar transação
            transaction.confirm()
            
            db.session.add(transaction)
            db.session.commit()
            
            logging.info(f"Tokens queimados: {amount} TC da carteira {admin_wallet.wallet_address}")
            return True, f"{amount} tokens queimados com sucesso"
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"Erro ao queimar tokens: {e}")
            return False, str(e)