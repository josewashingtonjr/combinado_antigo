from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

class User:
    def __init__(self, id=None, email=None, password_hash=None, phone=None, 
                 user_type=None, nome=None, created_at=None, active=True):
        self.id = id
        self.email = email
        self.password_hash = password_hash
        self.phone = phone
        self.user_type = user_type  # 'admin', 'prestador', 'cliente'
        self.nome = nome
        self.created_at = created_at or datetime.now()
        self.active = active
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def is_admin(self):
        return self.user_type == 'admin'
    
    def is_prestador(self):
        return self.user_type == 'prestador'
    
    def is_cliente(self):
        return self.user_type == 'cliente'

class OrdemServico:
    def __init__(self, id=None, prestador_id=None, cliente_phone=None, 
                 descricao=None, valor=None, data_agendada=None, 
                 plataforma_envio=None, status=None, link_id=None, 
                 created_at=None, cliente_id=None):
        self.id = id
        self.prestador_id = prestador_id
        self.cliente_phone = cliente_phone
        self.descricao = descricao
        self.valor = float(valor) if valor else 0.0
        self.data_agendada = data_agendada
        self.plataforma_envio = plataforma_envio  # 'whatsapp', 'telegram'
        self.status = status or 'pendente'  # 'pendente', 'aceito', 'garantido', 'finalizado', 'cancelado', 'em_disputa'
        self.link_id = link_id
        self.created_at = created_at or datetime.now()
        self.cliente_id = cliente_id

class Transacao:
    def __init__(self, id=None, ordem_id=None, tipo=None, valor=None, 
                 descricao=None, created_at=None):
        self.id = id
        self.ordem_id = ordem_id
        self.tipo = tipo  # 'escrow', 'pagamento', 'taxa', 'penalidade'
        self.valor = float(valor) if valor else 0.0
        self.descricao = descricao
        self.created_at = created_at or datetime.now()

class Configuracao:
    def __init__(self, id=None, chave=None, valor=None, descricao=None):
        self.id = id
        self.chave = chave
        self.valor = valor
        self.descricao = descricao

class AdminUser:
    def __init__(self, id=None, email=None, password_hash=None, papel=None, 
                 created_at=None, active=True):
        self.id = id
        self.email = email
        self.password_hash = password_hash
        self.papel = papel  # 'admin', 'suporte', 'atendente'
        self.created_at = created_at or datetime.now()
        self.active = active
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
