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
from wallet_models import Wallet, WalletTransaction, WalletType, EscrowType, EscrowStatus, TransactionType, EscrowType


class WalletService:
    """Serviço unificado para operações com carteiras digitais e tokens"""
    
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
        """Busca carteira de um usuário (USER ou ADMIN)"""
        return Wallet.query.filter_by(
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
    def create_escrow_wallet(order_id: int, escrow_type: EscrowType, amount: float = 0) -> Optional[Wallet]:
        """
        Cria uma carteira de escrow para uma ordem específica (RF002 - orquestração)
        
        Args:
            order_id: ID da ordem
            escrow_type: Tipo de escrow
            amount: Valor inicial para o escrow
        
        Returns:
            Carteira de escrow criada ou None se houver erro
        """
        try:
            wallet = Wallet.create_escrow_wallet(order_id, escrow_type)
            wallet.amount = Decimal(str(amount))
            wallet.escrow_status = EscrowStatus.ATIVA
            wallet.transaction_hash = wallet.calculate_hash()
            
            db.session.add(wallet)
            db.session.commit()
            
            logging.info(f"Carteira escrow criada: {wallet.wallet_address} com {amount:.2f} TC")
            return wallet
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"Erro ao criar carteira de escrow: {e}")
            return None
    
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
        Transfere tokens entre carteiras COM PROTEÇÃO CONTRA RACE CONDITION
        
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
            
            # 🔒 CRITICAL FIX: Verificação atômica diretamente no SQL
            # Usar UPDATE condicional que só executa se houver saldo suficiente
            result = db.session.execute(
                db.text("""
                    UPDATE wallets 
                    SET balance_available = balance_available - :amount
                    WHERE id = :from_wallet_id 
                    AND balance_available >= :amount
                    RETURNING balance_available, wallet_address
                """),
                {
                    'amount': float(amount),
                    'from_wallet_id': from_wallet.id
                }
            )
            
            updated_wallet = result.fetchone()
            if not updated_wallet:
                db.session.rollback()
                return False, f"Saldo insuficiente. Operação cancelada atomicamente."
            
            # Atualizar saldo da carteira destino atomicamente
            db.session.execute(
                db.text("""
                    UPDATE wallets 
                    SET balance_available = balance_available + :amount
                    WHERE id = :to_wallet_id
                """),
                {
                    'amount': float(amount),
                    'to_wallet_id': to_wallet.id
                }
            )
            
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
            
            # Confirmar transação
            transaction.confirm()
            
            db.session.add(transaction)
            db.session.commit()  # Commit libera automaticamente os locks
            
            logging.info(f"Transferência ATÔMICA: {amount} TC de {from_wallet.wallet_address} para {to_wallet.wallet_address}")
            return True, f"Transferência de {amount} tokens realizada com sucesso"
            
        except Exception as e:
            db.session.rollback()  # Garante que locks sejam liberados
            logging.error(f"Erro na transferência atômica: {e}")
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
    def mint_tokens(owner_id: int, amount: float, description: str = "") -> Tuple[bool, str]:
        """
        Cria novos tokens e os adiciona à carteira especificada.
        SEMPRE use este método para criar tokens - nunca faça UPDATE direto!
        
        Args:
            owner_id: ID do proprietário da carteira (0 para admin master)
            amount: Quantidade de tokens a criar
            description: Descrição da criação
            
        Returns:
            Tupla (sucesso, mensagem)
        """
        try:
            # Buscar carteira por owner_id (não por wallet_id)
            if owner_id == 0:
                # Carteira master admin
                wallet = WalletService.get_admin_wallet()
            else:
                # Carteira de usuário normal
                wallet = WalletService.get_user_wallet(owner_id)
            if not wallet:
                return False, "Carteira não encontrada"
            
            amount = Decimal(str(amount))
            
            # Adicionar tokens à carteira
            wallet.balance_available += amount
            
            # Registrar transação de mint
            transaction = WalletTransaction(
                from_wallet_id=None,  # Mint não tem origem
                to_wallet_id=wallet.id,
                amount=amount,
                description=description or f"Mint de tokens para {wallet.wallet_address}",
                transaction_type='mint',
                previous_hash='GENESIS-BLOCK'
            )
            transaction.confirm()
            
            db.session.add(transaction)
            db.session.commit()
            
            logging.info(f"MINT: {amount} TC criados para carteira {wallet.wallet_address}")
            return True, f"{amount} tokens criados com sucesso"
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"Erro no mint de tokens: {e}")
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
                transaction_type=TransactionType.ESCROW_RELEASE,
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
    def unlock_funds(wallet: Wallet, amount: float, description: str = "Desbloqueio de fundos", order_id: int = None) -> Tuple[bool, str]:
        """
        Desbloqueia fundos de uma carteira (RF002 - método para EscrowService)
        
        Args:
            wallet: Carteira para desbloquear fundos
            amount: Quantidade a desbloquear
            description: Descrição da operação
            order_id: ID da ordem relacionada
        
        Returns:
            Tupla (sucesso, mensagem)
        """
        try:
            amount = Decimal(str(amount))
            
            # Validar saldo bloqueado
            if wallet.balance_locked < amount:
                return False, f"Saldo bloqueado insuficiente. Bloqueado: {wallet.balance_locked}"
            
            # Desbloquear os tokens
            wallet.unlock_balance(amount)
            
            # Criar transação de desbloqueio
            transaction = WalletTransaction(
                from_wallet_id=wallet.id,
                to_wallet_id=wallet.id,  # Mesma carteira (apenas desbloqueio)
                amount=amount,
                description=f"UNLOCK: {description}",
                transaction_type=TransactionType.UNLOCK,
                order_id=order_id
            )
            transaction.confirm()
            
            db.session.add(transaction)
            db.session.commit()
            
            logging.info(f"Fundos desbloqueados: {amount} TC na carteira {wallet.wallet_address}")
            return True, f"{amount} fundos desbloqueados com sucesso"
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"Erro ao desbloquear fundos: {e}")
            return False, str(e)
    
    @staticmethod
    def release_tokens_guarantee(user_wallet: Wallet, amount: float, description: str = "Liberação de garantia", order_id: int = None) -> Tuple[bool, str]:
        """
        Libera tokens bloqueados como garantia
        
        Args:
            user_wallet: Carteira do usuário
            amount: Quantidade a liberar
            description: Descrição da operação
            order_id: ID da ordem relacionada
        
        Returns:
            Tupla (sucesso, mensagem)
        """
        try:
            amount = Decimal(str(amount))
            
            # Validar saldo bloqueado
            if user_wallet.balance_locked < amount:
                return False, f"Saldo bloqueado insuficiente. Bloqueado: {user_wallet.balance_locked}"
            
            # Desbloquear os tokens
            user_wallet.unlock_balance(amount)
            
            # Criar transação de desbloqueio
            transaction = WalletTransaction(
                from_wallet_id=user_wallet.id,
                to_wallet_id=user_wallet.id,  # Mesma carteira (apenas desbloqueio)
                amount=amount,
                description=f"DESBLOQUEIO: {description}",
                transaction_type='unlock',
                order_id=order_id
            )
            transaction.confirm()
            
            db.session.add(transaction)
            db.session.commit()
            
            logging.info(f"Tokens desbloqueados: {amount} TC na carteira {user_wallet.wallet_address}")
            return True, f"{amount} tokens desbloqueados com sucesso"
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"Erro ao liberar tokens de garantia: {e}")
            return False, str(e)
    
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
    
    # =====================================================================
    # MÉTODOS MIGRADOS DO TOKENSERVICE PARA COMPATIBILIDADE
    # =====================================================================
    
    @staticmethod
    def get_balance(user_id: int) -> float:
        """
        Obtém saldo total do usuário (disponível + bloqueado)
        
        Args:
            user_id: ID do usuário
            
        Returns:
            float: Saldo total em tokens
        """
        wallet = WalletService.get_user_wallet(user_id)
        if not wallet:
            return 0.0
        return float(wallet.balance_available + wallet.balance_locked)
    
    @staticmethod
    def get_available_balance(user_id: int) -> float:
        """
        Obtém saldo disponível de um usuário (RF006 - centralização)
        
        Args:
            user_id: ID do usuário
            
        Returns:
            Saldo disponível em tokens
        """
        wallet = WalletService.get_user_wallet(user_id)
        if wallet:
            return float(wallet.balance_available)
        return 0.0
    
    @staticmethod
    def get_locked_balance(user_id: int) -> float:
        """
        Obtém saldo bloqueado de um usuário (RF006 - centralização)
        
        Args:
            user_id: ID do usuário
            
        Returns:
            Saldo bloqueado em tokens
        """
        wallet = WalletService.get_user_wallet(user_id)
        if wallet:
            return float(wallet.balance_locked)
        return 0.0
    
    @staticmethod
    def has_sufficient_balance(user_id: int, amount: float) -> bool:
        """
        Verifica se usuário tem saldo disponível suficiente (RF006 - centralização)
        
        Args:
            user_id: ID do usuário
            amount: Quantidade necessária
            
        Returns:
            True se tem saldo suficiente
        """
        return WalletService.get_available_balance(user_id) >= amount
    
    @staticmethod
    def transfer_tokens(from_user_id: int, to_user_id: int, amount: float, description: str = "") -> Tuple[bool, str]:
        """
        Transfere tokens entre usuários
        
        Args:
            from_user_id: ID do usuário remetente
            to_user_id: ID do usuário destinatário  
            amount: Quantidade a transferir
            description: Descrição da transferência
            
        Returns:
            Tupla (sucesso, mensagem)
        """
        try:
            # Obter carteiras
            from_wallet = WalletService.get_user_wallet(from_user_id)
            to_wallet = WalletService.get_user_wallet(to_user_id)
            
            if not from_wallet:
                return False, "Carteira do remetente não encontrada"
            if not to_wallet:
                return False, "Carteira do destinatário não encontrada"
            
            # Realizar transferência
            success, msg = WalletService.transfer(from_wallet, to_wallet, amount, description)
            
            if success:
                logging.info(f"TokenService.transfer_tokens: {amount} tokens transferidos de {from_user_id} para {to_user_id}")
            
            return success, msg
            
        except Exception as e:
            logging.error(f"Erro na transferência: {e}")
            return False, str(e)
    
    @staticmethod
    def sell_tokens_to_user(user_id: int, amount: float, description: str = "") -> Tuple[bool, str]:
        """
        Admin vende tokens para usuário
        
        Args:
            user_id: ID do usuário comprador
            amount: Quantidade de tokens
            description: Descrição da venda
            
        Returns:
            Tupla (sucesso, mensagem)
        """
        try:
            # Obter carteira admin
            admin_wallet = WalletService.get_admin_wallet()
            if not admin_wallet:
                return False, "Carteira administrativa não encontrada"
            
            # Verificar se admin tem saldo
            if not admin_wallet.can_spend(Decimal(str(amount))):
                return False, f"Admin não possui saldo suficiente. Disponível: {admin_wallet.balance_available}"
            
            # Obter/criar carteira do usuário
            user_wallet = WalletService.get_user_wallet(user_id)
            if not user_wallet:
                # Obter CPF do usuário para criar carteira
                from models import User
                user = User.query.get(user_id)
                if not user or not user.cpf:
                    return False, "Usuário não encontrado ou CPF ausente"
                
                user_wallet = WalletService.create_wallet(WalletType.USER, user_id, user.cpf)
                if not user_wallet:
                    return False, "Falha ao criar carteira para destinatário"
            
            # Realizar transferência
            success, msg = WalletService.transfer(
                admin_wallet, 
                user_wallet, 
                amount, 
                description or f"Compra oficial de tokens por {user.nome if 'user' in locals() else f'usuário {user_id}'}"
            )
            
            if success:
                logging.info(f"TokenService.sell_tokens_to_user: Admin vendeu {amount} tokens para usuário {user_id}")
            
            return success, msg if success else f"Falha ao criar carteira para destinatário: {msg}"
            
        except Exception as e:
            logging.error(f"Erro na venda de tokens: {e}")
            return False, f"Erro interno: {str(e)}"
    
    @staticmethod
    def lock_tokens(wallet: Wallet, amount: float, description: str = "", order_id: int = None) -> Tuple[bool, str]:
        """
        Bloqueia tokens em uma carteira (move de disponível para bloqueado)
        
        Args:
            wallet: Carteira do usuário
            amount: Quantidade a bloquear
            description: Descrição da operação
            order_id: ID da ordem associada (opcional)
            
        Returns:
            Tupla (sucesso, mensagem)
        """
        try:
            amount = Decimal(str(amount))
            
            # Verificar saldo disponível
            if wallet.balance_available < amount:
                return False, f"Saldo insuficiente. Disponível: {wallet.balance_available:.2f}"
            
            # Criar transação de bloqueio
            transaction = WalletTransaction(
                from_wallet_id=wallet.id,
                to_wallet_id=wallet.id,  # Mesma carteira
                amount=amount,
                description=description,
                transaction_type='lock',
                order_id=order_id  # Associar à ordem quando fornecido
            )
            
            # Atualizar saldos
            wallet.balance_available -= amount
            wallet.balance_locked += amount
            
            # Confirmar transação
            transaction.confirm()
            
            db.session.add(transaction)
            db.session.commit()
            
            logging.info(f"Tokens bloqueados: {amount} TC na carteira {wallet.wallet_address}")
            return True, f"{amount} TC bloqueados com sucesso"
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"Erro ao bloquear tokens: {e}")
            return False, str(e)
    
    @staticmethod
    def unlock_tokens(wallet: Wallet, amount: float, description: str = "", order_id: int = None) -> Tuple[bool, str]:
        """
        Desbloqueia tokens em uma carteira (move de bloqueado para disponível)
        
        Args:
            wallet: Carteira do usuário
            amount: Quantidade a desbloquear
            description: Descrição da operação
            order_id: ID da ordem associada (opcional)
            
        Returns:
            Tupla (sucesso, mensagem)
        """
        try:
            amount = Decimal(str(amount))
            
            # Verificar saldo bloqueado
            if wallet.balance_locked < amount:
                return False, f"Saldo bloqueado insuficiente. Disponível: {wallet.balance_locked:.2f}"
            
            # Criar transação de desbloqueio
            transaction = WalletTransaction(
                from_wallet_id=wallet.id,
                to_wallet_id=wallet.id,  # Mesma carteira
                amount=amount,
                description=description,
                transaction_type='unlock',
                order_id=order_id  # Associar à ordem quando fornecido
            )
            
            # Atualizar saldos
            wallet.balance_locked -= amount
            wallet.balance_available += amount
            
            # Confirmar transação
            transaction.confirm()
            
            db.session.add(transaction)
            db.session.commit()
            
            logging.info(f"Tokens desbloqueados: {amount} TC na carteira {wallet.wallet_address}")
            return True, f"{amount} TC desbloqueados com sucesso"
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"Erro ao desbloquear tokens: {e}")
            return False, str(e)
    
    @staticmethod  
    def block_tokens_guarantee(user_id: int, amount: float, description: str = "", order_id: int = None) -> Tuple[bool, str]:
        """
        Bloqueia tokens como garantia
        
        Args:
            user_id: ID do usuário
            amount: Quantidade a bloquear
            description: Descrição do bloqueio
            order_id: ID da ordem (opcional)
            
        Returns:
            Tupla (sucesso, saldo_disponível_após_bloqueio)
        """
        try:
            wallet = WalletService.get_user_wallet(user_id)
            if not wallet:
                return False, "Carteira não encontrada"
            
            success, msg = WalletService.lock_tokens(wallet, amount, description or f"Garantia - OS #{order_id}", order_id)
            
            if success:
                logging.info(f"TokenService.block_tokens_guarantee: {amount} tokens bloqueados para usuário {user_id}. Saldo disponível: {wallet.balance_available}")
                return True, str(float(wallet.balance_available))
            else:
                return False, msg
                
        except Exception as e:
            logging.error(f"Erro ao bloquear garantia: {e}")
            return False, str(e)
    
    @staticmethod
    def audit_system_balances() -> dict:
        """
        Auditoria melhorada com filtragem de tokens legítimos do admin
        
        Returns:
            dict: Relatório de auditoria
        """
        try:
            relatorio = {
                'status': 'OK',
                'inconsistencias': [],
                'resumo': {},
                'usuarios_com_problemas': [],
                'acoes_recomendadas': [],
                'tokens_legitimos_ignorados': []
            }
            
            # Verificar carteiras ativas
            from models import User
            wallets = Wallet.query.filter_by(is_active=True).all()
            total_sistema = 0
            inconsistencias_reais = []
            
            for wallet in wallets:
                total_wallet = float(wallet.balance_available + wallet.balance_locked)
                total_sistema += total_wallet
                
                # Filtrar tokens legítimos do admin
                if wallet.wallet_address == 'ADMIN-MASTER-WALLET':
                    # Admin wallet é sempre legítimo - não auditar
                    relatorio['tokens_legitimos_ignorados'].append({
                        'tipo': 'admin_inicial',
                        'valor': total_wallet,
                        'motivo': 'Tokens administrativos iniciais - sempre legítimos'
                    })
                    continue
                
                if wallet.wallet_type == WalletType.USER and total_wallet > 0:
                    user = User.query.get(wallet.owner_id)
                    if user:
                        # Calcular saldo esperado baseado em transações
                        saldo_calculado = WalletService._calculate_expected_balance(wallet.id)
                        diferenca = total_wallet - saldo_calculado
                        
                        # Só reportar se diferença significativa (> 0.01 TC)
                        if abs(diferenca) > 0.01:
                            inconsistencias_reais.append({
                                'user_id': user.id,
                                'nome': user.nome,
                                'saldo_armazenado': total_wallet,
                                'saldo_calculado': saldo_calculado,
                                'diferenca': diferenca,
                                'pode_corrigir': abs(diferenca) <= 10.0  # Só corrigir até 10 TC
                            })
                        
                        relatorio['resumo'][f'user_{user.id}'] = {
                            'nome': user.nome,
                            'saldo': total_wallet,
                            'disponivel': float(wallet.balance_available),
                            'bloqueado': float(wallet.balance_locked)
                        }
            
            relatorio['inconsistencias'] = inconsistencias_reais
            relatorio['resumo']['total_sistema'] = total_sistema
            relatorio['resumo']['total_carteiras'] = len(wallets)
            
            if inconsistencias_reais:
                relatorio['status'] = 'INCONSISTENCIAS_DETECTADAS'
                relatorio['acoes_recomendadas'] = [
                    'Analise cada inconsistência antes de corrigir',
                    'Verifique histórico de transações dos usuários afetados',
                    'Só corrija valores pequenos (até 10 TC) automaticamente'
                ]
            
            return relatorio
            
        except Exception as e:
            logging.error(f"Erro na auditoria: {e}")
            return {
                'status': 'ERRO',
                'inconsistencias': [f'Erro na auditoria: {str(e)}'],
                'resumo': {},
                'usuarios_com_problemas': [],
                'acoes_recomendadas': [],
                'tokens_legitimos_ignorados': []
            }
    
    @staticmethod
    def _calculate_expected_balance(wallet_id: int) -> float:
        """
        Calcula saldo esperado baseado no histórico de transações
        
        Args:
            wallet_id: ID da carteira
            
        Returns:
            float: Saldo esperado
        """
        try:
            # Somar entradas
            entradas = WalletTransaction.query.filter(
                WalletTransaction.to_wallet_id == wallet_id,
                WalletTransaction.status == 'confirmed',
                WalletTransaction.transaction_type.in_(['transfer', 'purchase', 'service_payment', 'unlock'])
            ).with_entities(WalletTransaction.amount).all()
            
            # Somar saídas
            saidas = WalletTransaction.query.filter(
                WalletTransaction.from_wallet_id == wallet_id,
                WalletTransaction.status == 'confirmed',
                WalletTransaction.transaction_type.in_(['transfer', 'service_payment', 'lock'])
            ).with_entities(WalletTransaction.amount).all()
            
            total_entradas = sum([float(t.amount) for t in entradas])
            total_saidas = sum([float(t.amount) for t in saidas])
            
            return total_entradas - total_saidas
            
        except Exception as e:
            logging.error(f"Erro ao calcular saldo esperado: {e}")
            return 0.0
    
    @staticmethod
    def has_sufficient_balance(user_id: int, amount: float) -> bool:
        """
        Verifica se usuário tem saldo suficiente disponível
        
        Args:
            user_id: ID do usuário
            amount: Quantidade necessária
            
        Returns:
            bool: True se tem saldo suficiente
        """
        wallet = WalletService.get_user_wallet(user_id)
        if not wallet:
            return False
        return float(wallet.balance_available) >= amount
    
    @staticmethod
    def transfer_tokens_from_guarantee(from_user_id: int, to_user_id: int, amount: float, description: str = "") -> Tuple[bool, str]:
        """
        Transfere tokens da garantia (saldo bloqueado) de um usuário para outro
        
        Args:
            from_user_id: ID do usuário remetente
            to_user_id: ID do usuário destinatário
            amount: Quantidade a transferir
            description: Descrição da transferência
            
        Returns:
            Tupla (sucesso, mensagem)
        """
        try:
            from_wallet = WalletService.get_user_wallet(from_user_id)
            to_wallet = WalletService.get_user_wallet(to_user_id)
            
            if not from_wallet:
                return False, "Carteira do remetente não encontrada"
            if not to_wallet:
                return False, "Carteira do destinatário não encontrada"
            
            amount = Decimal(str(amount))
            
            # Verificar se tem saldo bloqueado suficiente
            if from_wallet.balance_locked < amount:
                return False, f"Saldo bloqueado insuficiente. Disponível: {from_wallet.balance_locked}"
            
            # Criar transação de desbloqueio + transferência
            transaction = WalletTransaction(
                from_wallet_id=from_wallet.id,
                to_wallet_id=to_wallet.id,
                amount=amount,
                description=description,
                transaction_type='transfer_from_guarantee'
            )
            
            # Atualizar saldos
            from_wallet.balance_locked -= amount
            to_wallet.balance_available += amount
            
            # Confirmar transação
            transaction.confirm()
            
            db.session.add(transaction)
            db.session.commit()
            
            logging.info(f"Transferência da garantia: {amount} TC de {from_wallet.wallet_address} para {to_wallet.wallet_address}")
            return True, f"Transferência de {amount} TC realizada com sucesso"
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"Erro na transferência da garantia: {e}")
            return False, str(e)
    
    @staticmethod
    def get_guaranteed_balance(user_id: int) -> float:
        """
        Retorna o saldo bloqueado (garantia) de um usuário
        
        Args:
            user_id: ID do usuário
            
        Returns:
            float: Saldo bloqueado como garantia
        """
        wallet = WalletService.get_user_wallet(user_id)
        return float(wallet.balance_locked) if wallet else 0.0
    
    @staticmethod
    def distribute_service_payment(cliente_id: int, prestador_id: int, valor_servico: float, 
                                 order_id: int = None) -> Tuple[bool, str]:
        """
        Distribui pagamento completo de serviço atomicamente:
        - 95% para prestador (valor líquido)
        - 5% para admin (taxa plataforma)
        - Libera taxa de contestação para cliente (15%)
        
        Args:
            cliente_id: ID do cliente pagador
            prestador_id: ID do prestador recebedor
            valor_servico: Valor total do serviço
            order_id: ID da ordem
            
        Returns:
            Tupla (sucesso, mensagem)
        """
        try:
            # Obter carteiras
            cliente_wallet = WalletService.get_user_wallet(cliente_id)
            prestador_wallet = WalletService.get_user_wallet(prestador_id)
            admin_wallet = Wallet.query.filter_by(wallet_address='ADMIN-MASTER-WALLET').first()
            
            if not cliente_wallet or not prestador_wallet or not admin_wallet:
                return False, "Uma das carteiras não foi encontrada"
            
            # Calcular valores (converter para Decimal)
            valor_servico_decimal = Decimal(str(valor_servico))
            valor_prestador = valor_servico_decimal * Decimal('0.95')  # 95%
            taxa_admin = valor_servico_decimal * Decimal('0.05')       # 5%
            taxa_contestacao = valor_servico_decimal * Decimal('0.15')  # 15% - será liberada para cliente
            
            # Verificar se cliente tem saldo bloqueado suficiente
            total_necessario = valor_prestador + taxa_admin + taxa_contestacao
            if Decimal(str(cliente_wallet.balance_locked)) < total_necessario:
                return False, f"Saldo bloqueado insuficiente. Necessário: {total_necessario:.2f}, Disponível: {cliente_wallet.balance_locked:.2f}"
            
            # Executar distribuição atomicamente (sem nested transaction)
            # 1. Transferir 95% para prestador (do bloqueado do cliente)
            cliente_wallet.balance_locked -= valor_prestador
            prestador_wallet.balance_available += valor_prestador
            
            # 2. Transferir 5% para admin (do bloqueado do cliente)
            cliente_wallet.balance_locked -= taxa_admin
            admin_wallet.balance_available += taxa_admin
            
            # 3. Liberar taxa de contestação para cliente (do bloqueado para disponível)
            cliente_wallet.balance_locked -= taxa_contestacao
            cliente_wallet.balance_available += taxa_contestacao
            
            # Criar transações para auditoria
            transactions = [
                WalletTransaction(
                    from_wallet_id=cliente_wallet.id,
                    to_wallet_id=prestador_wallet.id,
                    amount=valor_prestador,
                    description=f'Pagamento líquido (95%) - OS #{order_id}',
                    transaction_type='service_payment',
                    order_id=order_id
                ),
                WalletTransaction(
                    from_wallet_id=cliente_wallet.id,
                    to_wallet_id=admin_wallet.id,
                    amount=taxa_admin,
                    description=f'Taxa plataforma (5%) - OS #{order_id}',
                    transaction_type='platform_fee',
                    order_id=order_id
                ),
                WalletTransaction(
                    from_wallet_id=cliente_wallet.id,
                    to_wallet_id=cliente_wallet.id,
                    amount=taxa_contestacao,
                    description=f'Liberação taxa contestação (15%) - OS #{order_id}',
                    transaction_type='unlock',
                    order_id=order_id
                )
            ]
            
            # Confirmar e adicionar transações
            for tx in transactions:
                tx.confirm()
                db.session.add(tx)
            
            db.session.commit()
            
            logging.info(f"Distribuição de pagamento concluída para OS #{order_id}:")
            logging.info(f"  Prestador recebeu: {valor_prestador:.2f} TC (95%)")
            logging.info(f"  Admin recebeu: {taxa_admin:.2f} TC (5%)")
            logging.info(f"  Cliente recuperou: {taxa_contestacao:.2f} TC (15% taxa contestação)")
            
            return True, f"Pagamento distribuído com sucesso. Prestador: {valor_prestador:.2f} TC, Taxa: {taxa_admin:.2f} TC"
                
        except Exception as e:
            db.session.rollback()
            logging.error(f"Erro na distribuição do pagamento: {e}")
            return False, str(e)

    @staticmethod
    def mint_tokens_to_admin(amount: float, description: str = "Emissão inicial") -> Tuple[bool, str]:
        """
        Emite (cria) novos tokens diretamente para o admin
        
        Args:
            amount: Quantidade de tokens a emitir
            description: Descrição da emissão
            
        Returns:
            Tuple[bool, str]: (Sucesso, Mensagem)
        """
        try:
            if amount <= 0:
                return False, "Quantidade deve ser positiva"
            
            admin_wallet = WalletService.get_admin_wallet()
            if not admin_wallet:
                return False, "Carteira administrativa não encontrada"
            
            # Criar transação de mint
            transaction = WalletTransaction(
                from_wallet_id=None,  # Mint não tem origem
                to_wallet_id=admin_wallet.id,
                amount=amount,
                description=f"MINT: {description}",
                transaction_type='mint'
            )
            
            # Adicionar tokens à carteira admin
            admin_wallet.balance_available += amount
            
            # Confirmar transação
            transaction.confirm()
            
            db.session.add(transaction)
            db.session.commit()
            
            logging.info(f"Mint bem-sucedido: {amount} TC emitidos para admin - {description}")
            return True, f"{amount} tokens emitidos com sucesso"
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"Erro ao emitir tokens: {e}")
            return False, str(e)