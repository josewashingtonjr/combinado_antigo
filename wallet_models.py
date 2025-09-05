"""
Sistema de Carteiras Digitais para Token Combinado
Implementa carteiras segregadas com rastreabilidade completa
"""

from app import db
from datetime import datetime
import hashlib
import uuid
import time
from decimal import Decimal
from enum import Enum
from sqlalchemy import UniqueConstraint, Index


class WalletType(Enum):
    """Tipos de carteira no sistema"""
    USER = "user"           # Carteira de usuário
    ADMIN = "admin"         # Carteira administrativa (emissão/queima)
    ESCROW = "escrow"       # Carteira de escrow para ordens
    SYSTEM = "system"       # Carteira do sistema para taxas


class EscrowType(Enum):
    """Tipos de escrow para ordens de serviço"""
    PRINCIPAL = "PRINCIPAL"           # Valor principal do serviço
    PLATFORM_FEE = "PLATFORM_FEE"     # Taxa da plataforma
    GUARANTEE = "GUARANTEE"           # Garantia do prestador
    CONTESTATION = "CONTESTATION"    # Taxa de contestação
    PENALTY = "PENALTY"              # Penalidades e multas


class EscrowStatus(Enum):
    """Status da carteira de escrow (migrado de escrow_models)"""
    ATIVA = "ativa"         # Escrow ativo
    LIBERADA = "liberada"   # Fundos liberados
    REVERTIDA = "revertida" # Fundos devolvidos
    CONTESTADA = "contestada" # Em disputa
    RESOLVIDA = "resolvida" # Disputa resolvida


class Wallet(db.Model):
    """
    Carteira digital para armazenar tokens
    Cada entidade tem sua própria carteira identificada univocamente
    """
    __tablename__ = 'wallets'
    
    id = db.Column(db.Integer, primary_key=True)
    wallet_address = db.Column(db.String(100), unique=True, nullable=False, index=True)
    wallet_type = db.Column(db.Enum(WalletType), nullable=False)
    owner_id = db.Column(db.Integer, nullable=True)  # ID do usuário ou admin
    owner_cpf_hash = db.Column(db.String(64), nullable=True)  # Hash do CPF para usuários
    
    # Saldos segregados
    balance_available = db.Column(db.Numeric(15, 2), default=0, nullable=False)
    balance_locked = db.Column(db.Numeric(15, 2), default=0, nullable=False)
    
    # Metadados
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    is_active = db.Column(db.Boolean, default=True)
    
    # Para carteiras de escrow
    order_id = db.Column(db.Integer, db.ForeignKey('ordens_servico.id'), nullable=True)
    escrow_type = db.Column(db.Enum(EscrowType), nullable=True)
    
    # Campos de escrow migrados de escrow_models.py
    escrow_status = db.Column(db.Enum(EscrowStatus), default=EscrowStatus.ATIVA, nullable=True)
    amount = db.Column(db.Numeric(15, 2), default=0, nullable=True)  # Para carteiras escrow
    source_wallet = db.Column(db.String(255), nullable=True)  # Carteira de origem
    destination_wallet = db.Column(db.String(255), nullable=True)  # Carteira de destino
    released_at = db.Column(db.DateTime, nullable=True)
    released_by = db.Column(db.Integer, db.ForeignKey('admin_users.id'), nullable=True)
    release_reason = db.Column(db.Text, nullable=True)
    transaction_hash = db.Column(db.String(64), nullable=True)
    previous_hash = db.Column(db.String(64), nullable=True)
    
    # Relationships
    transactions_sent = db.relationship('WalletTransaction', 
                                       foreign_keys='WalletTransaction.from_wallet_id',
                                       backref='sender_wallet')
    transactions_received = db.relationship('WalletTransaction', 
                                           foreign_keys='WalletTransaction.to_wallet_id',
                                           backref='receiver_wallet')
    
    __table_args__ = (
        UniqueConstraint('order_id', 'escrow_type', name='uq_order_escrow_type'),
        Index('idx_wallet_type_owner', 'wallet_type', 'owner_id'),
    )
    
    @classmethod
    def generate_wallet_address(cls, wallet_type, identifier):
        """
        Gera endereço único para carteira
        USER: USER-{CPF_HASH}
        ADMIN: ADMIN-{UUID}
        ESCROW: ESCROW-{TYPE}-{ORDER_ID}
        """
        if wallet_type == WalletType.USER:
            # Para usuários, usar hash do CPF
            cpf_hash = hashlib.sha256(identifier.encode()).hexdigest()[:16].upper()
            return f"USER-{cpf_hash}"
        elif wallet_type == WalletType.ADMIN:
            # Para admin, usar UUID
            return f"ADMIN-{uuid.uuid4().hex[:16].upper()}"
        elif wallet_type == WalletType.ESCROW:
            # Para escrow, incluir tipo e ordem
            escrow_type, order_id = identifier
            return f"ESCROW-{escrow_type.value.upper()}-{order_id}"
        elif wallet_type == WalletType.SYSTEM:
            # Para sistema, identificador único
            return f"SYSTEM-{identifier.upper()}"
        else:
            raise ValueError(f"Invalid wallet type: {wallet_type}")
    
    @classmethod
    def create_user_wallet(cls, user_id, cpf):
        """Cria carteira para usuário com CPF como identificador"""
        cpf_clean = ''.join(filter(str.isdigit, cpf))
        cpf_hash = hashlib.sha256(cpf_clean.encode()).hexdigest()
        
        wallet = cls(
            wallet_address=cls.generate_wallet_address(WalletType.USER, cpf_clean),
            wallet_type=WalletType.USER,
            owner_id=user_id,
            owner_cpf_hash=cpf_hash
        )
        return wallet
    
    @classmethod
    def create_admin_wallet(cls, admin_id):
        """Cria carteira para administrador"""
        wallet = cls(
            wallet_address=cls.generate_wallet_address(WalletType.ADMIN, str(admin_id)),
            wallet_type=WalletType.ADMIN,
            owner_id=admin_id
        )
        return wallet
    
    @classmethod
    def create_escrow_wallet(cls, order_id, escrow_type):
        """Cria carteira de escrow para uma ordem"""
        wallet = cls(
            wallet_address=cls.generate_wallet_address(WalletType.ESCROW, (escrow_type, order_id)),
            wallet_type=WalletType.ESCROW,
            order_id=order_id,
            escrow_type=escrow_type
        )
        return wallet
    
    def get_total_balance(self):
        """Retorna saldo total (disponível + bloqueado)"""
        return float(self.balance_available + self.balance_locked)
    
    def can_spend(self, amount):
        """Verifica se pode gastar o valor solicitado"""
        return float(self.balance_available) >= float(amount)
    
    def lock_balance(self, amount):
        """Bloqueia parte do saldo disponível"""
        amount = Decimal(str(amount))
        if self.balance_available >= amount:
            self.balance_available -= amount
            self.balance_locked += amount
            return True
        return False
    
    def unlock_balance(self, amount):
        """Desbloqueia parte do saldo bloqueado"""
        amount = Decimal(str(amount))
        if self.balance_locked >= amount:
            self.balance_locked -= amount
            self.balance_available += amount
            return True
        return False
    
    # Métodos de escrow migrados de escrow_models.py
    def calculate_hash(self):
        """Calcula hash blockchain único para carteira escrow"""
        if self.wallet_type == WalletType.ESCROW:
            data = f"{self.order_id}{self.escrow_type.value if self.escrow_type else ''}{self.amount}{self.source_wallet}{time.time()}"
            return hashlib.sha256(data.encode()).hexdigest()
        return None
    
    def can_release(self):
        """Verifica se os fundos podem ser liberados (para escrow)"""
        return self.wallet_type == WalletType.ESCROW and self.escrow_status == EscrowStatus.ATIVA
    
    def can_revert(self):
        """Verifica se os fundos podem ser revertidos (para escrow)"""
        return (self.wallet_type == WalletType.ESCROW and 
                self.escrow_status in [EscrowStatus.ATIVA, EscrowStatus.CONTESTADA])
    
    def release_funds(self, destination_wallet, admin_id=None, reason=None):
        """Libera os fundos para carteira de destino (para escrow)"""
        if not self.can_release():
            return False, "Escrow não pode ser liberado no status atual"
        
        self.destination_wallet = destination_wallet
        self.escrow_status = EscrowStatus.LIBERADA
        self.released_at = datetime.now()
        self.released_by = admin_id
        self.release_reason = reason
        return True, "Fundos liberados com sucesso"
    
    def revert_funds(self, admin_id=None, reason=None):
        """Reverte os fundos para carteira de origem (para escrow)"""
        if not self.can_revert():
            return False, "Escrow não pode ser revertido no status atual"
        
        self.destination_wallet = self.source_wallet
        self.escrow_status = EscrowStatus.REVERTIDA
        self.released_at = datetime.now()
        self.released_by = admin_id
        self.release_reason = reason
        return True, "Fundos revertidos com sucesso"
    
    def contest(self):
        """Marca o escrow como contestado"""
        if self.wallet_type != WalletType.ESCROW or self.escrow_status != EscrowStatus.ATIVA:
            return False, "Apenas escrows ativos podem ser contestados"
        
        self.escrow_status = EscrowStatus.CONTESTADA
        return True, "Escrow marcado como contestado"
    
    def resolve_contest(self, destination_wallet, admin_id, reason):
        """Resolve uma contestação"""
        if self.wallet_type != WalletType.ESCROW or self.escrow_status != EscrowStatus.CONTESTADA:
            return False, "Apenas escrows contestados podem ser resolvidos"
        
        self.destination_wallet = destination_wallet
        self.escrow_status = EscrowStatus.RESOLVIDA
        self.released_at = datetime.now()
        self.released_by = admin_id
        self.release_reason = f"Contestação resolvida: {reason}"
        return True, "Contestação resolvida"

    def __repr__(self):
        if self.wallet_type == WalletType.ESCROW:
            return f'<Wallet {self.wallet_address} [ESCROW-{self.escrow_type.value if self.escrow_type else ""}]: Amount={self.amount}, Status={self.escrow_status.value if self.escrow_status else ""}>'
        return f'<Wallet {self.wallet_address}: Available={self.balance_available}, Locked={self.balance_locked}>'


class TransactionType(Enum):
    """Tipos de transação expandidos para incluir operações de escrow"""
    TRANSFER = "transfer"             # Transferência normal
    MINT = "mint"                    # Criação de tokens (apenas admin)
    BURN = "burn"                    # Destruição de tokens
    LOCK = "lock"                    # Bloqueio de tokens
    UNLOCK = "unlock"                # Desbloqueio de tokens
    # Tipos de escrow (migrado de EscrowTransaction)
    ESCROW_LOCK = "escrow_lock"       # Bloqueio para escrow
    ESCROW_RELEASE = "escrow_release" # Liberação de escrow
    ESCROW_REVERT = "escrow_revert"   # Reversão de escrow
    ESCROW_PENALTY = "escrow_penalty" # Penalidades de escrow
    ESCROW_DEPOSIT = "escrow_deposit" # Depósito em escrow


class WalletTransaction(db.Model):
    """
    Transação atômica entre carteiras unificada
    Registra TODAS as movimentações incluindo escrow
    """
    __tablename__ = 'wallet_transactions'
    
    id = db.Column(db.Integer, primary_key=True)
    transaction_id = db.Column(db.String(64), unique=True, nullable=False, default=lambda: uuid.uuid4().hex)
    
    # Carteiras envolvidas
    from_wallet_id = db.Column(db.Integer, db.ForeignKey('wallets.id'), nullable=True)
    to_wallet_id = db.Column(db.Integer, db.ForeignKey('wallets.id'), nullable=True)
    
    # Valor e descrição
    amount = db.Column(db.Numeric(15, 2), nullable=False)
    description = db.Column(db.Text)
    transaction_type = db.Column(db.Enum(TransactionType), nullable=False)  # Tipos unificados incluindo escrow
    
    # Hash chain para imutabilidade
    transaction_hash = db.Column(db.String(64), unique=True, nullable=False)
    previous_hash = db.Column(db.String(64), nullable=False, default='GENESIS')
    hash_timestamp = db.Column(db.Float, nullable=False)  # Timestamp fixo para cálculo de hash
    
    # Status e timestamps
    status = db.Column(db.Enum('pending', 'confirmed', 'failed', name='transaction_status'), 
                      default='pending', nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    confirmed_at = db.Column(db.DateTime)
    
    # Referência opcional a ordem de serviço
    order_id = db.Column(db.Integer, db.ForeignKey('ordens_servico.id'), nullable=True)
    
    # Índices para performance
    __table_args__ = (
        Index('idx_transaction_wallets', 'from_wallet_id', 'to_wallet_id'),
        Index('idx_transaction_hash', 'transaction_hash'),
        Index('idx_transaction_status', 'status'),
    )
    
    def calculate_hash(self):
        """Calcula hash da transação para garantir imutabilidade"""
        # Usar timestamp fixo armazenado para garantir consistência
        timestamp = self.hash_timestamp if hasattr(self, 'hash_timestamp') and self.hash_timestamp else time.time()
        
        # Normalizar valores para garantir consistência
        from_wallet = self.from_wallet_id if self.from_wallet_id is not None else "NULL"
        to_wallet = self.to_wallet_id if self.to_wallet_id is not None else "NULL"
        amount = f"{float(self.amount):.2f}"  # Sempre 2 casas decimais
        
        data = f"{self.transaction_id}{from_wallet}{to_wallet}{amount}{self.previous_hash}{timestamp}"
        return hashlib.sha256(data.encode()).hexdigest()
    
    def __init__(self, **kwargs):
        """Inicializa transação e calcula hash imediatamente para garantir imutabilidade"""
        super().__init__(**kwargs)
        # Garantir que transaction_id existe antes de calcular hash
        if not self.transaction_id:
            self.transaction_id = str(uuid.uuid4()).replace('-', '')
        # Garantir que created_at existe antes de calcular hash
        if not self.created_at:
            self.created_at = datetime.now()
        # Definir timestamp fixo para hash (imutável)
        if not hasattr(self, 'hash_timestamp') or not self.hash_timestamp:
            self.hash_timestamp = time.time()
        # Calcular hash apenas uma vez na criação
        if not self.transaction_hash:
            self.transaction_hash = self.calculate_hash()
    
    def confirm(self):
        """Confirma a transação sem recalcular hash (garante imutabilidade)"""
        self.status = 'confirmed'
        self.confirmed_at = datetime.now()
        # Hash já foi calculado na criação - não recalcular para manter imutabilidade
    
    def fail(self):
        """Marca transação como falha"""
        self.status = 'failed'
    
    def __repr__(self):
        return f'<WalletTransaction {self.transaction_id}: {self.amount} from {self.from_wallet_id} to {self.to_wallet_id}>'