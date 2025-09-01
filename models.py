from datetime import datetime
from decimal import Decimal
import uuid
from werkzeug.security import generate_password_hash, check_password_hash
from app import db

class User(db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    phone = db.Column(db.String(20))
    user_type = db.Column(db.Enum('admin', 'prestador', 'cliente', 'dual', name='user_types'), nullable=False)
    nome = db.Column(db.String(255), nullable=False)
    chave_pix = db.Column(db.String(255), nullable=True)  # Chave PIX para prestadores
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
    
    def get_saldo_tokens(self):
        """Get user's token balance"""
        carteira = CarteiraToken.query.filter_by(user_id=self.id).first()
        return float(carteira.saldo) if carteira else 0.0
    
    def add_tokens(self, quantidade, descricao="", ordem_id=None, origem_user_id=None, transacao_origem_id=None):
        """Add tokens to user's wallet with tracking"""
        carteira = CarteiraToken.query.filter_by(user_id=self.id).first()
        if not carteira:
            carteira = CarteiraToken(user_id=self.id, saldo=Decimal('0.0'), saldo_garantia=Decimal('0.0'))
            db.session.add(carteira)
        
        carteira.saldo += Decimal(str(quantidade))
        
        # Log the transaction with unique tracking code
        transacao = TransacaoToken(
            user_id=self.id,
            tipo='credito',
            quantidade=quantidade,
            descricao=descricao or f'Crédito de {quantidade} tokens',
            ordem_id=ordem_id,
            codigo_unico=str(uuid.uuid4()).replace('-', ''),
            origem_user_id=origem_user_id,
            transacao_origem_id=transacao_origem_id
        )
        db.session.add(transacao)
        # Note: commit is handled by caller
        return float(carteira.saldo)
    
    def remove_tokens(self, quantidade, descricao="", ordem_id=None, destino_user_id=None):
        """Remove tokens from user's wallet with tracking"""
        carteira = CarteiraToken.query.filter_by(user_id=self.id).first()
        if not carteira or carteira.saldo < quantidade:
            return False
        
        carteira.saldo -= Decimal(str(quantidade))
        
        # Log the transaction with unique tracking code
        transacao = TransacaoToken(
            user_id=self.id,
            tipo='debito',
            quantidade=quantidade,
            descricao=descricao or f'Débito de {quantidade} tokens',
            ordem_id=ordem_id,
            codigo_unico=str(uuid.uuid4()).replace('-', ''),
            origem_user_id=destino_user_id  # where the tokens are going
        )
        db.session.add(transacao)
        # Note: commit is handled by caller
        return float(carteira.saldo)
    
    def has_sufficient_tokens(self, quantidade):
        """Check if user has sufficient available token balance"""
        return self.get_saldo_tokens() >= quantidade
    
    def get_saldo_garantia(self):
        """Get user's tokens in guarantee"""
        carteira = CarteiraToken.query.filter_by(user_id=self.id).first()
        return float(carteira.saldo_garantia) if carteira else 0.0
    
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
    
    def block_tokens_guarantee(self, quantidade, descricao="", ordem_id=None):
        """Block tokens as guarantee"""
        carteira = CarteiraToken.query.filter_by(user_id=self.id).first()
        if not carteira or carteira.saldo < quantidade:
            return False
        
        # Move tokens from available to guarantee
        carteira.saldo -= Decimal(str(quantidade))
        carteira.saldo_garantia += Decimal(str(quantidade))
        
        # Log the transaction with unique tracking code
        transacao = TransacaoToken(
            user_id=self.id,
            tipo='debito',
            quantidade=quantidade,
            descricao=f'Bloqueio em garantia: {descricao}' if descricao else f'Bloqueio de {quantidade} tokens em garantia',
            ordem_id=ordem_id,
            codigo_unico=str(uuid.uuid4()).replace('-', '')
        )
        db.session.add(transacao)
        # Note: commit is handled by caller
        return float(carteira.saldo)
    
    def release_tokens_guarantee(self, quantidade, descricao="", ordem_id=None):
        """Release tokens from guarantee back to available balance"""
        carteira = CarteiraToken.query.filter_by(user_id=self.id).first()
        if not carteira or carteira.saldo_garantia < quantidade:
            return False
        
        # Move tokens from guarantee back to available
        carteira.saldo_garantia -= Decimal(str(quantidade))
        carteira.saldo += Decimal(str(quantidade))
        
        # Log the transaction with unique tracking code
        transacao = TransacaoToken(
            user_id=self.id,
            tipo='credito',
            quantidade=quantidade,
            descricao=f'Liberação de garantia: {descricao}' if descricao else f'Liberação de {quantidade} tokens da garantia',
            ordem_id=ordem_id,
            codigo_unico=str(uuid.uuid4()).replace('-', '')
        )
        db.session.add(transacao)
        # Note: commit is handled by caller
        return float(carteira.saldo)
    
    def debit_tokens_guarantee(self, quantidade, descricao="", ordem_id=None):
        """Debit tokens from guarantee (remove permanently)"""
        carteira = CarteiraToken.query.filter_by(user_id=self.id).first()
        if not carteira or carteira.saldo_garantia < quantidade:
            return False
        
        # Remove tokens from guarantee (they're gone)
        carteira.saldo_garantia -= Decimal(str(quantidade))
        
        # Log the transaction with unique tracking code
        transacao = TransacaoToken(
            user_id=self.id,
            tipo='debito',
            quantidade=quantidade,
            descricao=f'Débito de garantia: {descricao}' if descricao else f'Débito de {quantidade} tokens da garantia',
            ordem_id=ordem_id,
            codigo_unico=str(uuid.uuid4()).replace('-', '')
        )
        db.session.add(transacao)
        # Note: commit is handled by caller
        return float(carteira.saldo_garantia)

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
    status = db.Column(db.Enum('pendente', 'aceito', 'garantido', 'finalizado', 'aguardando_confirmacao_cliente', 'contestado', 'em_mediacao', 'cancelado', 'rejeitado', 'em_disputa', 'aguardando_prestador', name='order_status'), default='pendente')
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

    # Relationships
    transacoes = db.relationship('Transacao', backref='ordem', lazy=True)

class Transacao(db.Model):
    __tablename__ = 'transacoes'
    
    id = db.Column(db.Integer, primary_key=True)
    ordem_id = db.Column(db.Integer, db.ForeignKey('ordens_servico.id'), nullable=True)
    tipo = db.Column(db.Enum('escrow', 'pagamento', 'taxa', 'penalidade', 'rejeicao', name='transaction_types'), nullable=False)
    valor = db.Column(db.Numeric(10, 2), nullable=False)
    descricao = db.Column(db.Text)
    status = db.Column(db.Enum('processando', 'concluido', 'cancelado', 'erro', name='transaction_status'), default='concluido')
    usuario_origem_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)  # Quem iniciou/causou a transação
    usuario_destino_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)  # Destinatário dos fundos
    admin_responsavel_id = db.Column(db.Integer, db.ForeignKey('admin_users.id'), nullable=True)  # Admin responsável
    observacoes = db.Column(db.Text, nullable=True)  # Observações adicionais
    created_at = db.Column(db.DateTime, default=datetime.now)
    
    # Relationships
    usuario_origem = db.relationship('User', foreign_keys=[usuario_origem_id], backref='transacoes_enviadas')
    usuario_destino = db.relationship('User', foreign_keys=[usuario_destino_id], backref='transacoes_recebidas')
    admin_responsavel = db.relationship('AdminUser', foreign_keys=[admin_responsavel_id], backref='transacoes_administradas')
    
    def get_status_display(self):
        status_map = {
            'processando': 'Processando',
            'concluido': 'Concluído',
            'cancelado': 'Cancelado',
            'erro': 'Erro'
        }
        return status_map.get(self.status, 'Desconhecido')
    
    def get_tipo_display(self):
        tipo_map = {
            'escrow': 'Bloqueio (Escrow)',
            'pagamento': 'Pagamento',
            'taxa': 'Taxa da Plataforma',
            'penalidade': 'Penalidade',
            'rejeicao': 'Rejeição'
        }
        return tipo_map.get(self.tipo, 'Desconhecido')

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

class CarteiraToken(db.Model):
    __tablename__ = 'carteira_tokens'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    saldo = db.Column(db.Numeric(15, 2), nullable=False, default=0.0)  # Saldo disponível em Tokens Combinado
    saldo_garantia = db.Column(db.Numeric(15, 2), nullable=False, default=0.0)  # Tokens bloqueados em garantia
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    
    # Relationships
    user = db.relationship('User', backref='carteira_token')
    
    def __repr__(self):
        return f'<CarteiraToken user_id={self.user_id}, saldo={self.saldo}>'

class TransacaoToken(db.Model):
    __tablename__ = 'transacoes_tokens'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    tipo = db.Column(db.Enum('credito', 'debito', 'compra', 'saque', 'multa', 'bonus', 'criacao_admin', name='token_transaction_types'), nullable=False)
    quantidade = db.Column(db.Numeric(15, 2), nullable=False)
    descricao = db.Column(db.Text)
    ordem_id = db.Column(db.Integer, db.ForeignKey('ordens_servico.id'), nullable=True)  # Link to service order if applicable
    admin_id = db.Column(db.Integer, db.ForeignKey('admin_users.id'), nullable=True)  # Admin who created the tokens
    
    # Campos para rastreamento único de tokens
    codigo_unico = db.Column(db.String(64), unique=True, nullable=False, default=lambda: str(uuid.uuid4()).replace('-', ''))  # Código único para cada transação
    origem_user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)  # De onde os tokens vieram
    transacao_origem_id = db.Column(db.Integer, db.ForeignKey('transacoes_tokens.id'), nullable=True)  # Transação que originou estes tokens
    
    created_at = db.Column(db.DateTime, default=datetime.now)
    
    # Relationships
    user = db.relationship('User', foreign_keys=[user_id], backref='transacoes_tokens')
    origem_user = db.relationship('User', foreign_keys=[origem_user_id])
    transacao_origem = db.relationship('TransacaoToken', foreign_keys=[transacao_origem_id], remote_side=[id])
    ordem = db.relationship('OrdemServico', backref='transacoes_tokens')
    
    def __repr__(self):
        return f'<TransacaoToken user_id={self.user_id}, tipo={self.tipo}, quantidade={self.quantidade}>'