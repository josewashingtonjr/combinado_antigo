from datetime import datetime
from decimal import Decimal
import uuid
import logging
from werkzeug.security import generate_password_hash, check_password_hash
from app import db
import hashlib

class User(db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    phone = db.Column(db.String(20))
    cpf = db.Column(db.String(14), unique=True, nullable=True)  # CPF único para identificação da carteira
    user_type = db.Column(db.Enum('admin', 'prestador', 'cliente', 'dual', name='user_types'), nullable=False)
    nome = db.Column(db.String(255), nullable=False)
    chave_pix = db.Column(db.String(255), nullable=True)  # Chave PIX para prestadores
    wallet_address = db.Column(db.String(100), unique=True, nullable=True)  # Endereço da carteira digital
    preferred_role = db.Column(db.Enum('prestador', 'cliente', name='preferred_roles'), nullable=True)  # Papel preferido
    first_login_completed = db.Column(db.Boolean, default=False)  # Indica se já completou o primeiro login
    created_at = db.Column(db.DateTime, default=datetime.now)
    active = db.Column(db.Boolean, default=True)

    # Relationships
    ordens_prestador = db.relationship('OrdemServico', foreign_keys='OrdemServico.prestador_id', backref='prestador')
    ordens_cliente = db.relationship('OrdemServico', foreign_keys='OrdemServico.cliente_id', backref='cliente')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def is_admin(self):
        return self.user_type == 'admin'
    
    def is_prestador(self):
        return self.user_type in ['prestador', 'dual']
    
    def is_cliente(self):
        return self.user_type in ['cliente', 'dual']
    
    def is_dual(self):
        return self.user_type == 'dual'
    
    def can_be_prestador(self):
        return self.user_type in ['prestador', 'dual']
    
    def can_be_cliente(self):
        return self.user_type in ['cliente', 'dual']
    
    def create_wallet(self):
        """Cria carteira digital para o usuário usando CPF como identificador único"""
        from wallet_models import Wallet, WalletType
        from services.wallet_service import WalletService
        
        if not self.cpf:
            return None, "CPF é obrigatório para criar carteira"
        
        # Verificar se já tem carteira
        if self.wallet_address:
            return WalletService.get_wallet(self.wallet_address), "Carteira já existe"
        
        # Criar carteira baseada no tipo de usuário
        # Admin usa carteira ADMIN que pode criar/queimar tokens
        if self.is_admin() or self.user_type == 'admin':
            wallet = WalletService.create_wallet(WalletType.ADMIN, owner_id=self.id)
        else:
            wallet = WalletService.create_wallet(WalletType.USER, owner_id=self.id, cpf=self.cpf)
        
        if wallet:
            self.wallet_address = wallet.wallet_address
            db.session.commit()
            return wallet, "Carteira criada com sucesso"
        
        return None, "Erro ao criar carteira"
    
    def get_wallet(self):
        """Retorna a carteira digital do usuário"""
        from services.wallet_service import WalletService
        
        if self.wallet_address:
            return WalletService.get_wallet(self.wallet_address)
        return None
    
    def get_saldo_tokens(self):
        """DEPRECATED - RF006: Use WalletService.get_available_balance() instead"""
        from services.wallet_service import WalletService
        return WalletService.get_available_balance(self.id)
    
    def add_tokens(self, quantidade, descricao="", ordem_id=None, origem_user_id=None, transacao_origem_id=None):
        """DEPRECATED - RF005: Use WalletService.transfer_funds() instead"""
        from services.wallet_service import WalletService
        admin_wallet = WalletService.get_admin_wallet()
        user_wallet = WalletService.get_user_wallet(self.id)
        if admin_wallet and user_wallet:
            success, msg = WalletService.transfer_funds(admin_wallet, user_wallet, quantidade, descricao, ordem_id)
            return WalletService.get_balance(self.id) if success else False
        return False
    
    def remove_tokens(self, quantidade, descricao="", ordem_id=None, destino_user_id=None):
        """DEPRECATED - RF005: Use WalletService.transfer_funds() instead"""
        from services.wallet_service import WalletService
        admin_wallet = WalletService.get_admin_wallet()
        user_wallet = WalletService.get_user_wallet(self.id)
        if admin_wallet and user_wallet:
            success, msg = WalletService.transfer_funds(user_wallet, admin_wallet, quantidade, descricao, ordem_id)
            return WalletService.get_balance(self.id) if success else False
        return False
    
    def has_sufficient_tokens(self, quantidade):
        """DEPRECATED - RF006: Use WalletService.has_sufficient_balance() instead"""
        from services.wallet_service import WalletService
        return WalletService.has_sufficient_balance(self.id, quantidade)
    
    def get_saldo_garantia(self):
        """Get user's tokens in guarantee"""
        from services.wallet_service import WalletService
        
        # Buscar carteira do usuário
        wallet = WalletService.get_user_wallet(self.id)
        if wallet:
            return float(wallet.balance_locked)
        return 0.0
    
    def get_total_tokens(self):
        """Get user's total tokens (available + guarantee)"""
        return self.get_saldo_tokens() + self.get_saldo_garantia()
    
    def get_tokens_blocked_for_order(self, ordem_id):
        """Get amount of tokens blocked for a specific order"""
        ordem = OrdemServico.query.get(ordem_id)
        if not ordem:
            return 0.0
        
        # Check if order is still active (would have tokens blocked)
        if ordem.status not in ['aceito', 'garantido', 'aguardando_confirmacao_cliente', 'contestado', 'em_mediacao']:
            return 0.0
        
        # For CLIENTS: blocked amount is the full service value (payment guarantee)
        if ordem.cliente_id == self.id:
            return float(ordem.valor)
        
        # For SERVICE PROVIDERS: blocked amount is based on guarantee blocking rate
        elif ordem.prestador_id == self.id:
            # Get guarantee blocking rate from configuration
            taxa_bloqueio_config = Configuracao.query.filter_by(chave='taxa_bloqueio_garantia').first()
            
            if taxa_bloqueio_config and taxa_bloqueio_config.valor:
                # Use specific guarantee blocking rate
                taxa_bloqueio = float(taxa_bloqueio_config.valor) / 100
                return float(ordem.valor) * taxa_bloqueio
            else:
                # Fallback to old calculation method (max between penalty and service fee)
                taxa_desistencia_config = Configuracao.query.filter_by(chave='taxa_penalidade_desistencia').first()
                taxa_servico_config = Configuracao.query.filter_by(chave='taxa_transacao').first()
                
                taxa_desistencia = float(taxa_desistencia_config.valor) / 100 if taxa_desistencia_config else 0.10
                taxa_servico = float(taxa_servico_config.valor) / 100 if taxa_servico_config else 0.035
                
                # Calculate the blocked amount (penalty/service fee guarantee)
                valor_taxa_desistencia = float(ordem.valor) * taxa_desistencia
                valor_taxa_servico = float(ordem.valor) * taxa_servico
                return max(valor_taxa_desistencia, valor_taxa_servico)
        
        return 0.0

    def get_order_blocking_details(self, ordem_id):
        """Get detailed breakdown of tokens blocked for an order"""
        try:
            from services.tax_calculator import TaxCalculator
            
            ordem = OrdemServico.query.get(ordem_id)
            if not ordem:
                return {'total': 0, 'service_value': 0, 'contestation_fee': 0, 'guarantee': 0}
            
            valor_servico = float(ordem.valor)
            
            # Calculate contestation fee
            contestation_fee = TaxCalculator.calculate_contestation_fee(valor_servico)
            
            if self.id == ordem.cliente_id:
                # Cliente: bloqueio = valor do serviço + taxa de contestação
                return {
                    'total': valor_servico + contestation_fee,
                    'service_value': valor_servico,
                    'contestation_fee': contestation_fee,
                    'guarantee': 0,
                    'type': 'client_payment'
                }
            elif self.id == ordem.prestador_id:
                # Prestador: usar taxa de bloqueio configurada no admin
                from models import Configuracao
                
                # Buscar taxa de bloqueio de garantia configurada
                taxa_bloqueio_config = Configuracao.query.filter_by(chave='taxa_bloqueio_garantia').first()
                taxa_bloqueio = float(taxa_bloqueio_config.valor) / 100 if taxa_bloqueio_config else 0.10
                
                # Buscar taxa de transação configurada
                taxa_transacao_config = Configuracao.query.filter_by(chave='taxa_transacao').first()
                taxa_transacao = float(taxa_transacao_config.valor) / 100 if taxa_transacao_config else 0.05
                
                # Buscar taxa de penalidade configurada
                taxa_penalidade_config = Configuracao.query.filter_by(chave='taxa_penalidade_desistencia').first()
                taxa_penalidade = float(taxa_penalidade_config.valor) / 100 if taxa_penalidade_config else 0.10
                
                # Calcular valores usando as taxas configuradas
                total_bloqueado = valor_servico * taxa_bloqueio
                taxa_servico = valor_servico * taxa_transacao
                taxa_penalidade_valor = valor_servico * taxa_penalidade
                
                return {
                    'total': total_bloqueado,
                    'service_value': 0,
                    'contestation_fee': 0,
                    'guarantee': total_bloqueado,
                    'service_fee': taxa_servico,
                    'penalty_fee': taxa_penalidade_valor,
                    'type': 'provider_guarantee'
                }
            else:
                return {'total': 0, 'service_value': 0, 'contestation_fee': 0, 'guarantee': 0}
                
        except Exception as e:
            logging.error(f"Error getting order blocking details for order {ordem_id}: {e}")
            return {'total': 0, 'service_value': 0, 'contestation_fee': 0, 'guarantee': 0}
    
    def block_tokens_guarantee(self, quantidade, descricao="", ordem_id=None):
        """Block tokens as guarantee (migrated to WalletService)"""
        try:
            from services.wallet_service import WalletService
            success, msg = WalletService.block_tokens_guarantee(
                user_id=self.id,
                amount=quantidade,
                description=descricao,
                order_id=ordem_id
            )
            return success
        except Exception as e:
            logging.error(f"Error blocking tokens: {e}")
        return False
    
    def release_tokens_guarantee(self, quantidade, descricao="", ordem_id=None):
        """Release tokens from guarantee back to available balance (migrated to WalletService)"""
        try:
            from services.wallet_service import WalletService
            wallet = WalletService.get_user_wallet(self.id)
            if wallet:
                success, msg = WalletService.unlock_tokens(wallet, quantidade, descricao)
                return success
        except Exception as e:
            logging.error(f"Error releasing tokens: {e}")
        return False
    
    def debit_tokens_guarantee(self, quantidade, descricao="", ordem_id=None):
        """Debit tokens from guarantee (remove permanently) (migrated to WalletService)"""
        try:
            from services.wallet_service import WalletService
            wallet = WalletService.get_user_wallet(self.id)
            if wallet:
                # Primeiro desbloquear, depois debitar
                WalletService.unlock_tokens(wallet, quantidade, f"Debito: {descricao}")
                success, msg = WalletService.debit_tokens(wallet, quantidade, descricao)
                return success
        except Exception as e:
            logging.error(f"Error debiting tokens: {e}")
        return False

class AdminUser(db.Model):
    __tablename__ = 'admin_users'
    
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    papel = db.Column(db.Enum('admin', 'suporte', 'atendente', name='admin_roles'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    active = db.Column(db.Boolean, default=True)
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class OrdemServico(db.Model):
    __tablename__ = 'ordens_servico'
    
    id = db.Column(db.Integer, primary_key=True)
    prestador_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    cliente_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    cliente_phone = db.Column(db.String(20))
    descricao = db.Column(db.Text, nullable=False)
    valor = db.Column(db.Numeric(10, 2), nullable=False)
    data_agendada = db.Column(db.DateTime, nullable=False)
    plataforma_envio = db.Column(db.Enum('whatsapp', 'telegram', 'manual', name='platform_types'), nullable=False)
    status = db.Column(db.Enum('rascunho', 'pendente', 'aceito', 'garantido', 'finalizado', 'aguardando_confirmacao_cliente', 'contestado', 'em_mediacao', 'cancelado', 'rejeitado', 'em_disputa', 'aguardando_prestador', name='order_status'), default='pendente')
    link_id = db.Column(db.String(255), unique=True, nullable=False)
    
    # Campos financeiros
    taxa_paga = db.Column(db.Numeric(10, 2), nullable=True, default=0)  # Taxa que o prestador pagou
    valor_recebido = db.Column(db.Numeric(10, 2), nullable=True)  # Valor líquido recebido pelo prestador
    
    # Campos de avaliação do cliente
    nota_cliente = db.Column(db.Integer, nullable=True)  # Nota de 1 a 5
    comentario_avaliacao = db.Column(db.Text, nullable=True)  # Comentário do cliente
    data_confirmacao_cliente = db.Column(db.DateTime, nullable=True)  # Quando cliente confirmou
    
    # Campos de contestação
    motivo_contestacao = db.Column(db.Text, nullable=True)  # Motivo da contestação
    data_contestacao = db.Column(db.DateTime, nullable=True)  # Quando foi contestado
    
    # Campos de mediação administrativa
    resolucao_admin = db.Column(db.Text, nullable=True)  # Resolução do admin
    resolvido_por_admin = db.Column(db.Integer, db.ForeignKey('admin_users.id'), nullable=True)  # Qual admin resolveu
    data_resolucao_admin = db.Column(db.DateTime, nullable=True)  # Quando foi resolvido
    
    created_at = db.Column(db.DateTime, default=datetime.now)
    
    def get_prestador(self):
        """Get the service provider for this order"""
        return User.query.get(self.prestador_id)
    
    def get_client_total_needed(self):
        """Get total tokens needed for client to accept this order"""
        try:
            from services.tax_calculator import TaxCalculator
            client_calc = TaxCalculator.calculate_client_total_needed(float(self.valor))
            return client_calc['total_needed']
        except Exception:
            # Fallback calculation if TaxCalculator fails
            return float(self.valor) * 1.15  # 15% contestation fee
    

    # Relationships removidas: tabela Transacao obsoleta foi removida

class Configuracao(db.Model):
    __tablename__ = 'configuracoes'
    
    id = db.Column(db.Integer, primary_key=True)
    chave = db.Column(db.String(255), unique=True, nullable=False)
    valor = db.Column(db.Text, nullable=False)
    descricao = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    
    @classmethod
    def get_config(cls, chave, default=None):
        """Get configuration value by key"""
        config = cls.query.filter_by(chave=chave).first()
        return config.valor if config else default
    
    @classmethod
    def set_config(cls, chave, valor, descricao=None):
        """Set configuration value"""
        config = cls.query.filter_by(chave=chave).first()
        if config:
            config.valor = valor
            if descricao:
                config.descricao = descricao
        else:
            config = cls(chave=chave, valor=valor, descricao=descricao)
            db.session.add(config)
        db.session.commit()
        return config

class ConvitePrestador(db.Model):
    __tablename__ = 'convites_prestador'
    
    id = db.Column(db.Integer, primary_key=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    codigo_convite = db.Column(db.String(255), unique=True, nullable=False)
    nome_prestador = db.Column(db.String(255), nullable=False)
    telefone_prestador = db.Column(db.String(20), nullable=False)  # Telefone do prestador convidado
    servico_solicitado = db.Column(db.Text, nullable=False)
    valor_estimado = db.Column(db.Numeric(10, 2), nullable=True)
    data_agendada = db.Column(db.DateTime, nullable=True)
    status = db.Column(db.Enum('ativo', 'usado', 'expirado', 'recusado', name='invite_status'), default='ativo')
    prestador_cadastrado_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)  # ID do prestador que usou o convite
    ordem_gerada_id = db.Column(db.Integer, db.ForeignKey('ordens_servico.id'), nullable=True)  # ID da ordem gerada a partir do convite
    used_at = db.Column(db.DateTime, nullable=True)  # Quando o convite foi usado
    data_expiracao = db.Column(db.DateTime, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    
    # Relationships
    cliente = db.relationship('User', foreign_keys=[cliente_id], backref='convites_enviados')
    prestador_cadastrado = db.relationship('User', foreign_keys=[prestador_cadastrado_id], backref='convites_utilizados')
    ordem_gerada = db.relationship('OrdemServico', foreign_keys=[ordem_gerada_id], backref='convite_origem')
    
    def is_valid(self):
        """Verifica se o convite ainda é válido"""
        return self.status == 'ativo' and self.data_expiracao > datetime.now()
    
    def get_status_display(self):
        status_map = {
            'ativo': 'Ativo',
            'usado': 'Aceito',
            'expirado': 'Expirado',
            'recusado': 'Recusado'
        }
        return status_map.get(self.status, 'Desconhecido')

# Tabelas antigas removidas - Sistema migrado completamente para Wallet Digital