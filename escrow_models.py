"""
Modelos de Carteiras de Escrow para Ordens de Serviço
Sistema de segregação de fundos com carteiras separadas por finalidade
"""

from app import db
from sqlalchemy import Enum
from datetime import datetime
import enum
import uuid


class EscrowType(enum.Enum):
    """Tipos de carteiras de escrow para cada ordem"""
    PRINCIPAL = "principal"  # Valor principal do serviço
    PLATFORM_FEE = "platform_fee"  # Taxa da plataforma
    GUARANTEE = "guarantee"  # Garantia do prestador
    CONTESTATION = "contestation"  # Fundos durante contestação


class EscrowStatus(enum.Enum):
    """Status da carteira de escrow"""
    ATIVA = "ativa"  # Escrow ativo
    LIBERADA = "liberada"  # Fundos liberados
    REVERTIDA = "revertida"  # Fundos devolvidos
    CONTESTADA = "contestada"  # Em disputa
    RESOLVIDA = "resolvida"  # Disputa resolvida


class EscrowWallet(db.Model):
    """Carteira de Escrow para segregação de fundos de ordens"""
    __tablename__ = 'escrow_wallets'
    
    id = db.Column(db.Integer, primary_key=True)
    wallet_address = db.Column(db.String(255), unique=True, nullable=False)
    ordem_id = db.Column(db.Integer, db.ForeignKey('ordens_servico.id'), nullable=False)
    escrow_type = db.Column(db.Enum(EscrowType), nullable=False)
    status = db.Column(db.Enum(EscrowStatus), default=EscrowStatus.ATIVA, nullable=False)
    
    # Valores
    amount = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    
    # Carteiras relacionadas
    source_wallet = db.Column(db.String(255), nullable=True)  # Carteira de origem
    destination_wallet = db.Column(db.String(255), nullable=True)  # Carteira de destino definida
    
    # Rastreabilidade
    created_at = db.Column(db.DateTime, default=datetime.now)
    released_at = db.Column(db.DateTime, nullable=True)
    released_by = db.Column(db.Integer, db.ForeignKey('admin_users.id'), nullable=True)
    release_reason = db.Column(db.Text, nullable=True)
    
    # Hash chain para imutabilidade
    transaction_hash = db.Column(db.String(64), nullable=True)
    previous_hash = db.Column(db.String(64), nullable=True)
    
    def __init__(self, ordem_id, escrow_type, amount=0, source_wallet=None):
        """Cria uma nova carteira de escrow"""
        self.ordem_id = ordem_id
        self.escrow_type = escrow_type
        self.amount = amount
        self.source_wallet = source_wallet
        self.status = EscrowStatus.ATIVA
        
        # Gerar endereço único
        unique_id = str(uuid.uuid4()).split('-')[0].upper()
        self.wallet_address = f"ESCROW-{escrow_type.value.upper()}-ORDER{ordem_id}-{unique_id}"
        
        # Gerar hash blockchain único
        self.transaction_hash = self.calculate_hash()
    
    def calculate_hash(self):
        """Calcula hash blockchain único para a carteira escrow"""
        import hashlib
        import time
        timestamp = time.time()
        data = f"{self.ordem_id}{self.escrow_type.value}{self.amount}{self.source_wallet}{timestamp}"
        return hashlib.sha256(data.encode()).hexdigest()
    
    def can_release(self):
        """Verifica se os fundos podem ser liberados"""
        return self.status == EscrowStatus.ATIVA
    
    def can_revert(self):
        """Verifica se os fundos podem ser revertidos"""
        return self.status in [EscrowStatus.ATIVA, EscrowStatus.CONTESTADA]
    
    def release_funds(self, destination_wallet, admin_id=None, reason=None):
        """Libera os fundos para a carteira de destino"""
        if not self.can_release():
            return False, "Escrow não pode ser liberado no status atual"
        
        self.destination_wallet = destination_wallet
        self.status = EscrowStatus.LIBERADA
        self.released_at = datetime.now()
        self.released_by = admin_id
        self.release_reason = reason
        return True, "Fundos liberados com sucesso"
    
    def revert_funds(self, admin_id=None, reason=None):
        """Reverte os fundos para a carteira de origem"""
        if not self.can_revert():
            return False, "Escrow não pode ser revertido no status atual"
        
        self.destination_wallet = self.source_wallet
        self.status = EscrowStatus.REVERTIDA
        self.released_at = datetime.now()
        self.released_by = admin_id
        self.release_reason = reason
        return True, "Fundos revertidos com sucesso"
    
    def contest(self):
        """Marca o escrow como contestado"""
        if self.status != EscrowStatus.ATIVA:
            return False, "Apenas escrows ativos podem ser contestados"
        
        self.status = EscrowStatus.CONTESTADA
        return True, "Escrow marcado como contestado"
    
    def resolve_contest(self, destination_wallet, admin_id, reason):
        """Resolve uma contestação"""
        if self.status != EscrowStatus.CONTESTADA:
            return False, "Apenas escrows contestados podem ser resolvidos"
        
        self.destination_wallet = destination_wallet
        self.status = EscrowStatus.RESOLVIDA
        self.released_at = datetime.now()
        self.released_by = admin_id
        self.release_reason = f"Contestação resolvida: {reason}"
        return True, "Contestação resolvida"


class EscrowTransaction(db.Model):
    """Registro de transações de escrow para auditoria"""
    __tablename__ = 'escrow_transactions'
    
    id = db.Column(db.Integer, primary_key=True)
    escrow_wallet_id = db.Column(db.Integer, db.ForeignKey('escrow_wallets.id'), nullable=False)
    transaction_type = db.Column(db.String(50), nullable=False)  # deposit, release, revert
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    
    from_wallet = db.Column(db.String(255), nullable=True)
    to_wallet = db.Column(db.String(255), nullable=True)
    
    # Hash chain
    transaction_hash = db.Column(db.String(64), unique=True, nullable=False)
    previous_hash = db.Column(db.String(64), nullable=True)
    
    # Metadados
    description = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.now)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    
    # Relacionamentos
    escrow_wallet = db.relationship('EscrowWallet', backref='transactions')