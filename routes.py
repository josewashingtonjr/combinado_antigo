"""
Sistema de rotas para a plataforma Combinado
Gestão de ordens de serviço, carteiras e transações
"""

from flask import render_template, request, redirect, url_for, flash, session, jsonify
from app import app, db
from models import User, OrdemServico, ConvitePrestador, Configuracao, AdminUser
from wallet_models import Wallet, WalletTransaction, WalletType
from escrow_models import EscrowWallet
from services.wallet_service import WalletService
from services.escrow_service import EscrowService
from services.transaction_processor import TransactionProcessor
from functools import wraps
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash
import logging
import os
import secrets
import string

# Configure logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

# Session Manager
class SessionManager:
    @staticmethod
    def get_current_user():
        if 'user_id' in session:
            return User.query.get(session['user_id'])
        return None
    
    @staticmethod
    def check_session_timeout():
        if 'last_activity' in session:
            last_activity = datetime.fromisoformat(session['last_activity'])
            if datetime.now() - last_activity > timedelta(minutes=30):
                session.clear()
                return False
        session['last_activity'] = datetime.now().isoformat()
        return True

# Decorators
def require_login(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not SessionManager.check_session_timeout():
            flash('Sua sessão expirou. Por favor, faça login novamente.', 'warning')
            return redirect(url_for('login'))
        if 'user_id' not in session:
            flash('Por favor, faça login primeiro', 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def require_prestador(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        user = SessionManager.get_current_user()
        if not user:
            flash('Por favor, faça login primeiro', 'error')
            return redirect(url_for('login'))
        if user.user_type not in ['prestador', 'dual']:
            flash('Acesso negado. Esta área é exclusiva para prestadores.', 'error')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

def require_cliente(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        user = SessionManager.get_current_user()
        if not user:
            flash('Por favor, faça login primeiro', 'error')
            return redirect(url_for('login'))
        if user.user_type not in ['cliente', 'dual']:
            flash('Acesso negado. Esta área é exclusiva para clientes.', 'error')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'admin_id' not in session:
            flash('Acesso negado. Login de administrador necessário.', 'error')
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated_function

# Public Routes
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(password):
            session['user_id'] = user.id
            session['last_activity'] = datetime.now().isoformat()
            flash('Login realizado com sucesso!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Email ou senha inválidos', 'error')
    
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        # Capturar dados do formulário
        name = request.form.get('name')
        email = request.form.get('email')
        password = request.form.get('password')
        cpf = request.form.get('cpf')
        phone = request.form.get('phone')
        user_type = request.form.get('user_type')
        
        # Validar dados
        if not all([name, email, password, cpf, phone, user_type]):
            flash('Todos os campos são obrigatórios', 'error')
            return render_template('register.html')
        
        # Verificar se usuário já existe
        if User.query.filter_by(email=email).first():
            flash('Email já cadastrado', 'error')
            return render_template('register.html')
        
        if User.query.filter_by(cpf=cpf).first():
            flash('CPF já cadastrado', 'error')
            return render_template('register.html')
        
        # Criar novo usuário
        try:
            user = User(
                name=name,
                email=email,
                cpf=cpf,
                phone=phone,
                user_type=user_type
            )
            user.set_password(password)
            
            # Criar carteira automaticamente
            wallet, msg = user.create_wallet()
            if not wallet:
                logger.warning(f"Erro ao criar carteira para {email}: {msg}")
            
            db.session.add(user)
            db.session.commit()
            
            flash('Cadastro realizado com sucesso! Faça login para continuar.', 'success')
            return redirect(url_for('login'))
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"Erro ao registrar usuário: {e}")
            flash('Erro ao criar cadastro. Tente novamente.', 'error')
    
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logout realizado com sucesso!', 'success')
    return redirect(url_for('index'))

# Dashboard Routes
@app.route('/dashboard')
@require_login
def dashboard():
    user = SessionManager.get_current_user()
    if user.user_type == 'prestador':
        return redirect(url_for('prestador'))
    elif user.user_type == 'cliente':
        return redirect(url_for('cliente'))
    elif user.user_type == 'dual':
        return render_template('dashboard.html', user=user)
    return render_template('dashboard.html', user=user)

@app.route('/prestador')
@require_prestador
def prestador():
    user = SessionManager.get_current_user()
    user_id = user.id
    
    # Buscar ordens de serviço
    orders = OrdemServico.query.filter_by(prestador_id=user_id).order_by(OrdemServico.created_at.desc()).all()
    
    # Buscar convites aceitos que ainda não geraram ordens
    convites_aceitos = ConvitePrestador.query.filter_by(
        prestador_cadastrado_id=user_id,
        status='usado',
        ordem_gerada_id=None
    ).order_by(ConvitePrestador.used_at.desc()).all()
    
    # Calcular totais financeiros
    total_servicos = len([o for o in orders if o.status == 'finalizado'])
    total_faturamento = sum([float(o.valor) for o in orders if o.status == 'finalizado'])
    total_taxas_pagas = sum([float(o.taxa_paga or 0) for o in orders if o.status == 'finalizado'])
    total_recebido = sum([float(o.valor_recebido or 0) for o in orders if o.status == 'finalizado'])
    
    financial_data = {
        'total_servicos': total_servicos,
        'total_faturamento': total_faturamento,
        'total_taxas_pagas': total_taxas_pagas,
        'total_recebido': total_recebido
    }
    
    # Informações de tokens
    saldo_tokens = user.get_saldo_tokens()
    saldo_garantia = user.get_saldo_garantia()
    total_tokens = user.get_total_tokens()
    
    # Buscar transações da carteira
    wallet = WalletService.get_user_wallet(user.id)
    token_transactions = []
    if wallet:
        token_transactions = WalletTransaction.query.filter(
            (WalletTransaction.from_wallet_id == wallet.id) | 
            (WalletTransaction.to_wallet_id == wallet.id)
        ).order_by(WalletTransaction.created_at.desc()).limit(20).all()
    
    return render_template('prestador.html', 
                         orders=orders, 
                         user=user, 
                         financial_data=financial_data,
                         saldo_tokens=saldo_tokens, 
                         saldo_garantia=saldo_garantia, 
                         total_tokens=total_tokens,
                         token_transactions=token_transactions, 
                         convites_aceitos=convites_aceitos)

@app.route('/cliente')
@require_cliente
def cliente():
    user = SessionManager.get_current_user()
    
    # Buscar ordens de serviço
    orders = OrdemServico.query.filter_by(cliente_id=user.id).order_by(OrdemServico.created_at.desc()).all()
    
    # Buscar convites criados
    convites = ConvitePrestador.query.filter_by(cliente_id=user.id).order_by(ConvitePrestador.created_at.desc()).all()
    
    # Informações de tokens
    saldo_tokens = user.get_saldo_tokens()
    saldo_garantia = user.get_saldo_garantia()
    total_tokens = user.get_total_tokens()
    
    return render_template('cliente.html', 
                         orders=orders, 
                         user=user, 
                         convites=convites,
                         saldo_tokens=saldo_tokens,
                         saldo_garantia=saldo_garantia,
                         total_tokens=total_tokens)

# Convites Routes
@app.route('/cliente/criar_convite', methods=['GET', 'POST'])
@require_cliente
def cliente_criar_convite():
    """Cliente cria convite para prestador específico"""
    if request.method == 'POST':
        user = SessionManager.get_current_user()
        
        prestador_email = request.form.get('prestador_email')
        servico_descricao = request.form.get('servico_descricao')
        valor_esperado = request.form.get('valor_esperado')
        data_esperada = request.form.get('data_esperada')
        
        # Validar prestador
        prestador = User.query.filter_by(email=prestador_email).first()
        if not prestador:
            flash('Prestador não encontrado com este email', 'error')
            return render_template('cliente_criar_convite.html')
        
        if prestador.user_type not in ['prestador', 'dual']:
            flash('Este usuário não é um prestador de serviços', 'error')
            return render_template('cliente_criar_convite.html')
        
        # Criar convite
        try:
            # Gerar código único
            codigo = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(8))
            while ConvitePrestador.query.filter_by(codigo_convite=codigo).first():
                codigo = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(8))
            
            convite = ConvitePrestador(
                codigo_convite=codigo,
                cliente_id=user.id,
                nome_prestador=prestador.nome,
                telefone_prestador=prestador.telefone,
                servico_solicitado=servico_descricao,
                valor_estimado=float(valor_esperado) if valor_esperado else None,
                data_agendada=datetime.strptime(data_esperada, '%Y-%m-%d') if data_esperada else None,
                status='ativo',
                data_expiracao=datetime.now() + timedelta(days=7)
            )
            
            db.session.add(convite)
            db.session.commit()
            
            flash(f'Convite criado com sucesso! Código: {codigo}', 'success')
            return redirect(url_for('cliente_ver_convite', convite_id=convite.id))
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"Erro ao criar convite: {e}")
            flash('Erro ao criar convite. Tente novamente.', 'error')
    
    return render_template('cliente_criar_convite.html')

@app.route('/cliente/convites')
@require_cliente
def cliente_listar_convites():
    """Lista convites criados pelo cliente"""
    user = SessionManager.get_current_user()
    convites = ConvitePrestador.query.filter_by(cliente_id=user.id).order_by(ConvitePrestador.created_at.desc()).all()
    return render_template('cliente_listar_convites.html', convites=convites)

@app.route('/cliente/convite/<int:convite_id>')
@require_cliente
def cliente_ver_convite(convite_id):
    """Visualiza detalhes de um convite específico"""
    user = SessionManager.get_current_user()
    convite = ConvitePrestador.query.filter_by(id=convite_id, cliente_id=user.id).first()
    
    if not convite:
        flash('Convite não encontrado', 'error')
        return redirect(url_for('cliente_listar_convites'))
    
    return render_template('cliente_ver_convite.html', convite=convite)

@app.route('/convite/<codigo>')
def convite_prestador(codigo):
    """Página pública para prestador aceitar convite"""
    convite = ConvitePrestador.query.filter_by(codigo_convite=codigo).first()
    
    if not convite:
        flash('Convite não encontrado', 'error')
        return redirect(url_for('index'))
    
    # Verificar validade
    if convite.data_expiracao < datetime.now():
        return render_template('convite_expirado.html', convite=convite)
    
    # Verificar se já foi usado
    if convite.status == 'usado':
        flash('Este convite já foi utilizado', 'info')
        if convite.ordem_gerada_id:
            ordem = OrdemServico.query.get(convite.ordem_gerada_id)
            if ordem:
                return redirect(url_for('ver_ordem', ordem_id=ordem.id))
    
    return render_template('convite_prestador_simple.html', convite=convite)

@app.route('/aceitar_convite/<codigo>', methods=['POST'])
def aceitar_convite(codigo):
    """Prestador aceita convite e faz login/cadastro"""
    convite = ConvitePrestador.query.filter_by(codigo_convite=codigo).first()
    
    if not convite:
        flash('Convite não encontrado', 'error')
        return redirect(url_for('index'))
    
    # Verificar validade
    if convite.data_expiracao < datetime.now():
        flash('Este convite expirou', 'error')
        return redirect(url_for('index'))
    
    # Verificar se já foi usado
    if convite.status == 'usado':
        flash('Este convite já foi utilizado', 'info')
        return redirect(url_for('index'))
    
    # Redirecionar para login se prestador tem telefone
    if convite.telefone_prestador:
        session['convite_codigo'] = codigo
        flash('Faça login para aceitar o convite', 'info')
        return redirect(url_for('login'))
    
    # Se não tem prestador específico, permitir cadastro
    session['convite_codigo'] = codigo
    return redirect(url_for('register'))

@app.route('/recusar_convite/<codigo>', methods=['POST'])
def recusar_convite(codigo):
    """Prestador recusa convite"""
    convite = ConvitePrestador.query.filter_by(codigo_convite=codigo).first()
    
    if not convite:
        flash('Convite não encontrado', 'error')
        return redirect(url_for('index'))
    
    # Verificar validade
    if convite.data_expiracao < datetime.now():
        flash('Este convite expirou', 'error')
        return redirect(url_for('index'))
    
    # Verificar se já foi usado
    if convite.status == 'usado':
        flash('Este convite já foi utilizado', 'info')
        return redirect(url_for('index'))
    
    try:
        # Atualizar status para recusado
        convite.status = 'recusado'
        convite.used_at = datetime.now()
        db.session.commit()
        
        flash('Convite recusado com sucesso', 'info')
        return redirect(url_for('index'))
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"Erro ao recusar convite: {e}")
        flash('Erro ao recusar convite', 'error')
        return redirect(url_for('index'))

@app.route('/confirmar_ordem_convite/<int:convite_id>', methods=['POST'])
@require_prestador
def confirmar_ordem_convite(convite_id):
    """Prestador confirma e gera ordem a partir do convite"""
    user = SessionManager.get_current_user()
    
    convite = ConvitePrestador.query.get(convite_id)
    if not convite:
        flash('Convite não encontrado', 'error')
        return redirect(url_for('prestador'))
    
    # Verificar se o prestador tem acesso ao convite
    if convite.prestador_cadastrado_id != user.id:
        flash('Você não tem permissão para acessar este convite', 'error')
        return redirect(url_for('prestador'))
    
    # Capturar modificações do prestador
    servico_descricao = request.form.get('servico_descricao', convite.servico_descricao)
    valor_final = float(request.form.get('valor_final', convite.valor_esperado or 0))
    data_execucao = request.form.get('data_execucao')
    
    if data_execucao:
        data_execucao = datetime.strptime(data_execucao, '%Y-%m-%d')
    else:
        data_execucao = convite.data_esperada or datetime.now()
    
    # Verificar saldo do prestador para garantia
    config = Configuracao.get_config()
    taxa_garantia = float(config.taxa_garantia) if config and config.taxa_garantia else 0.1
    valor_garantia = valor_final * taxa_garantia
    
    saldo_prestador = user.get_saldo_tokens()
    if saldo_prestador < valor_garantia:
        flash(f'Você precisa ter {valor_garantia:.2f} TC para garantia. Saldo atual: {saldo_prestador:.2f} TC. Compre tokens primeiro.', 'warning')
        return redirect(url_for('wallet_view'))
    
    # Verificar saldo do cliente
    cliente = User.query.get(convite.cliente_id)
    if not cliente:
        flash('Cliente não encontrado', 'error')
        return redirect(url_for('prestador'))
    
    saldo_cliente = cliente.get_saldo_tokens()
    if saldo_cliente < valor_final:
        flash(f'Cliente não possui saldo suficiente. Saldo: R$ {saldo_cliente:.2f}', 'error')
        return redirect(url_for('prestador'))
    
    # Criar ordem de serviço
    try:
        # Gerar código único para a ordem
        codigo_os = f"OS-{datetime.now().strftime('%Y%m%d')}-{OrdemServico.query.count() + 1:04d}"
        
        ordem = OrdemServico(
            codigo=codigo_os,
            cliente_id=convite.cliente_id,
            prestador_id=user.id,
            descricao=servico_descricao,
            valor=valor_final,
            data_execucao=data_execucao,
            status='pendente_aceitacao',
            origem='convite',
            convite_id=convite.id
        )
        
        db.session.add(ordem)
        
        # Atualizar convite
        convite.status = 'usado'
        convite.used_at = datetime.now()
        convite.prestador_cadastrado_id = user.id
        convite.ordem_gerada_id = ordem.id
        convite.valor_final = valor_final
        convite.modificado_prestador = True
        
        db.session.commit()
        
        flash(f'Ordem de serviço {codigo_os} criada com sucesso!', 'success')
        return redirect(url_for('ver_ordem', ordem_id=ordem.id))
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"Erro ao criar ordem: {e}")
        flash('Erro ao criar ordem. Tente novamente.', 'error')
        return redirect(url_for('prestador'))

# Order Routes
@app.route('/criar_os', methods=['GET', 'POST'])
@require_login
def criar_os():
    """Criar ordem de serviço diretamente"""
    if request.method == 'POST':
        user = SessionManager.get_current_user()
        
        # Capturar dados do formulário
        if user.user_type in ['cliente', 'dual']:
            prestador_email = request.form.get('prestador_email')
            prestador = User.query.filter_by(email=prestador_email).first()
            if not prestador:
                flash('Prestador não encontrado', 'error')
                return render_template('criar_os.html')
            cliente_id = user.id
            prestador_id = prestador.id
        else:
            cliente_email = request.form.get('cliente_email')
            cliente = User.query.filter_by(email=cliente_email).first()
            if not cliente:
                flash('Cliente não encontrado', 'error')
                return render_template('criar_os.html')
            cliente_id = cliente.id
            prestador_id = user.id
        
        descricao = request.form.get('descricao')
        valor = float(request.form.get('valor'))
        data_execucao = datetime.strptime(request.form.get('data_execucao'), '%Y-%m-%d')
        
        # Verificar saldo do cliente
        cliente = User.query.get(cliente_id)
        if cliente.get_saldo_tokens() < valor:
            flash('Cliente não possui saldo suficiente', 'error')
            return render_template('criar_os.html')
        
        # Criar ordem
        try:
            codigo = f"OS-{datetime.now().strftime('%Y%m%d')}-{OrdemServico.query.count() + 1:04d}"
            
            ordem = OrdemServico(
                codigo=codigo,
                cliente_id=cliente_id,
                prestador_id=prestador_id,
                descricao=descricao,
                valor=valor,
                data_execucao=data_execucao,
                status='pendente_aceitacao',
                origem='direto'
            )
            
            db.session.add(ordem)
            db.session.commit()
            
            flash(f'Ordem {codigo} criada com sucesso!', 'success')
            return redirect(url_for('ver_ordem', ordem_id=ordem.id))
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"Erro ao criar ordem: {e}")
            flash('Erro ao criar ordem', 'error')
    
    return render_template('criar_os.html')

@app.route('/ordem/<int:ordem_id>')
@require_login
def ver_ordem(ordem_id):
    """Visualizar ordem de serviço"""
    user = SessionManager.get_current_user()
    ordem = OrdemServico.query.get(ordem_id)
    
    if not ordem:
        flash('Ordem não encontrada', 'error')
        return redirect(url_for('dashboard'))
    
    # Verificar acesso
    if ordem.cliente_id != user.id and ordem.prestador_id != user.id:
        flash('Você não tem permissão para visualizar esta ordem', 'error')
        return redirect(url_for('dashboard'))
    
    # Buscar transações relacionadas
    transacoes = WalletTransaction.query.filter_by(reference_id=str(ordem.id), transaction_type='escrow').order_by(WalletTransaction.created_at.desc()).all()
    
    return render_template('ver_ordem.html', ordem=ordem, transacoes=transacoes, user=user)

@app.route('/aceitar_ordem/<int:ordem_id>', methods=['POST'])
@require_login
def aceitar_ordem(ordem_id):
    """Aceitar ordem de serviço"""
    user = SessionManager.get_current_user()
    ordem = OrdemServico.query.get(ordem_id)
    
    if not ordem:
        flash('Ordem não encontrada', 'error')
        return redirect(url_for('dashboard'))
    
    # Verificar se é o prestador
    if ordem.prestador_id != user.id:
        flash('Apenas o prestador pode aceitar a ordem', 'error')
        return redirect(url_for('ver_ordem', ordem_id=ordem_id))
    
    # Verificar status
    if ordem.status != 'pendente_aceitacao':
        flash('Esta ordem não está pendente de aceitação', 'error')
        return redirect(url_for('ver_ordem', ordem_id=ordem_id))
    
    # Processar aceitação
    try:
        processor = TransactionProcessor()
        success, message = processor.process_order_acceptance(ordem.id)
        
        if success:
            flash('Ordem aceita com sucesso! Tokens bloqueados em garantia.', 'success')
        else:
            flash(f'Erro ao aceitar ordem: {message}', 'error')
            
    except Exception as e:
        logger.error(f"Erro ao aceitar ordem: {e}")
        flash('Erro ao processar aceitação', 'error')
    
    return redirect(url_for('ver_ordem', ordem_id=ordem_id))

@app.route('/finalizar_servico/<int:ordem_id>', methods=['POST'])
@require_prestador
def finalizar_servico(ordem_id):
    """Prestador finaliza o serviço"""
    user = SessionManager.get_current_user()
    ordem = OrdemServico.query.get(ordem_id)
    
    if not ordem:
        flash('Ordem não encontrada', 'error')
        return redirect(url_for('prestador'))
    
    if ordem.prestador_id != user.id:
        flash('Apenas o prestador pode finalizar o serviço', 'error')
        return redirect(url_for('ver_ordem', ordem_id=ordem_id))
    
    if ordem.status != 'em_andamento':
        flash('Ordem não está em andamento', 'error')
        return redirect(url_for('ver_ordem', ordem_id=ordem_id))
    
    try:
        ordem.status = 'aguardando_confirmacao'
        ordem.data_finalizacao_prestador = datetime.now()
        db.session.commit()
        
        flash('Serviço marcado como finalizado. Aguardando confirmação do cliente.', 'success')
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"Erro ao finalizar serviço: {e}")
        flash('Erro ao finalizar serviço', 'error')
    
    return redirect(url_for('ver_ordem', ordem_id=ordem_id))

@app.route('/confirmar_servico/<int:ordem_id>', methods=['POST'])
@require_cliente
def confirmar_servico(ordem_id):
    """Cliente confirma que o serviço foi realizado"""
    user = SessionManager.get_current_user()
    ordem = OrdemServico.query.get(ordem_id)
    
    if not ordem:
        flash('Ordem não encontrada', 'error')
        return redirect(url_for('cliente'))
    
    if ordem.cliente_id != user.id:
        flash('Apenas o cliente pode confirmar o serviço', 'error')
        return redirect(url_for('ver_ordem', ordem_id=ordem_id))
    
    if ordem.status != 'aguardando_confirmacao':
        flash('Ordem não está aguardando confirmação', 'error')
        return redirect(url_for('ver_ordem', ordem_id=ordem_id))
    
    try:
        processor = TransactionProcessor()
        success, message = processor.process_service_completion(ordem.id)
        
        if success:
            flash('Serviço confirmado! Pagamento liberado ao prestador.', 'success')
        else:
            flash(f'Erro ao confirmar serviço: {message}', 'error')
            
    except Exception as e:
        logger.error(f"Erro ao confirmar serviço: {e}")
        flash('Erro ao processar confirmação', 'error')
    
    return redirect(url_for('ver_ordem', ordem_id=ordem_id))

# Admin Routes
@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        admin = AdminUser.query.filter_by(email=username).first()
        if admin and admin.check_password(password):
            session['admin_id'] = admin.id
            flash('Login administrativo realizado com sucesso!', 'success')
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Credenciais inválidas', 'error')
    
    return render_template('admin/login.html')

@app.route('/admin')
@admin_required
def admin_dashboard():
    # Estatísticas gerais
    total_users = User.query.count()
    total_orders = OrdemServico.query.count()
    total_transactions = WalletTransaction.query.count()
    
    # Estatísticas de tokens
    total_supply = db.session.query(db.func.sum(Wallet.balance)).scalar() or 0
    total_blocked = db.session.query(db.func.sum(EscrowWallet.balance)).scalar() or 0
    
    stats = {
        'total_users': total_users,
        'total_orders': total_orders,
        'total_transactions': total_transactions,
        'total_supply': total_supply,
        'total_blocked': total_blocked,
        'total_circulation': total_supply - total_blocked
    }
    
    # Últimas transações
    recent_transactions = WalletTransaction.query.order_by(WalletTransaction.created_at.desc()).limit(10).all()
    
    return render_template('admin/admin_dashboard.html', 
                         stats=stats, 
                         recent_transactions=recent_transactions)

@app.route('/admin/users')
@admin_required
def admin_users():
    users = User.query.all()
    return render_template('admin/admin_users.html', users=users)

@app.route('/admin/configuracoes', methods=['GET', 'POST'])
@admin_required
def admin_configuracoes():
    if request.method == 'POST':
        # Atualizar configurações
        taxa_garantia = request.form.get('taxa_garantia')
        taxa_plataforma = request.form.get('taxa_plataforma')
        
        try:
            config = Configuracao.get_config()
            config.taxa_garantia = float(taxa_garantia) / 100
            config.taxa_plataforma = float(taxa_plataforma) / 100
            db.session.commit()
            
            flash('Configurações atualizadas com sucesso!', 'success')
        except Exception as e:
            db.session.rollback()
            logger.error(f"Erro ao atualizar configurações: {e}")
            flash('Erro ao atualizar configurações', 'error')
    
    config = Configuracao.get_config()
    return render_template('admin/admin_configuracoes.html', config=config)

@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_id', None)
    flash('Logout administrativo realizado', 'success')
    return redirect(url_for('index'))

# Admin Routes Adicionais
@app.route('/admin/tokens', methods=['GET', 'POST'])
@admin_required
def admin_tokens():
    """Gestão de tokens - mint e burn"""
    if request.method == 'POST':
        action = request.form.get('action')
        amount = float(request.form.get('amount', 0))
        description = request.form.get('description', '')
        
        try:
            from services.wallet_service import WalletService
            wallet_service = WalletService()
            
            if action == 'mint':
                success, message = wallet_service.mint_tokens(amount, description)
            elif action == 'burn':
                success, message = wallet_service.burn_tokens(amount, description)
            else:
                flash('Ação inválida', 'error')
                return redirect(url_for('admin_tokens'))
            
            if success:
                flash(message, 'success')
            else:
                flash(f'Erro: {message}', 'error')
                
        except Exception as e:
            logger.error(f"Erro na gestão de tokens: {e}")
            flash('Erro ao processar operação', 'error')
    
    # Buscar estatísticas
    try:
        total_supply = db.session.query(db.func.sum(Wallet.balance_available + Wallet.balance_locked)).scalar() or 0
        admin_wallet = Wallet.query.filter_by(wallet_type=WalletType.ADMIN).first()
        admin_balance = admin_wallet.balance_available if admin_wallet else 0
        
        recent_transactions = WalletTransaction.query.filter(
            WalletTransaction.transaction_type.in_(['mint', 'burn'])
        ).order_by(WalletTransaction.created_at.desc()).limit(10).all()
        
        return render_template('admin_tokens.html',
                             total_supply=total_supply,
                             admin_balance=admin_balance,
                             recent_transactions=recent_transactions)
    except Exception as e:
        logger.error(f"Erro ao carregar admin tokens: {e}")
        return render_template('admin_tokens.html',
                             total_supply=0,
                             admin_balance=0,
                             recent_transactions=[])

@app.route('/admin/auditoria')
@admin_required
def admin_auditoria():
    """Auditoria do sistema"""
    try:
        # Buscar transações recentes
        transactions = WalletTransaction.query.order_by(
            WalletTransaction.created_at.desc()
        ).limit(100).all()
        
        # Estatísticas de auditoria
        total_transactions = WalletTransaction.query.count()
        total_amount = db.session.query(db.func.sum(WalletTransaction.amount)).scalar() or 0
        
        return render_template('admin_auditoria.html',
                             transactions=transactions,
                             total_transactions=total_transactions,
                             total_amount=total_amount)
    except Exception as e:
        logger.error(f"Erro ao carregar auditoria: {e}")
        return render_template('admin_auditoria.html',
                             transactions=[],
                             total_transactions=0,
                             total_amount=0)

@app.route('/admin/disputas')
@admin_required
def admin_disputas():
    """Gestão de disputas"""
    try:
        # Buscar ordens em disputa
        disputed_orders = OrdemServico.query.filter_by(status='em_disputa').all()
        
        return render_template('admin_disputas.html',
                             disputed_orders=disputed_orders)
    except Exception as e:
        logger.error(f"Erro ao carregar disputas: {e}")
        return render_template('admin_disputas.html',
                             disputed_orders=[])

@app.route('/admin/wallets')
@admin_required
def admin_wallets():
    """Gestão de carteiras"""
    try:
        # Buscar todas as carteiras
        wallets = Wallet.query.order_by(Wallet.created_at.desc()).all()
        
        # Estatísticas
        total_wallets = len(wallets)
        total_balance = sum(w.balance_available + w.balance_locked for w in wallets)
        
        return render_template('admin_wallets.html',
                             wallets=wallets,
                             total_wallets=total_wallets,
                             total_balance=total_balance)
    except Exception as e:
        logger.error(f"Erro ao carregar carteiras: {e}")
        return render_template('admin_wallets.html',
                             wallets=[],
                             total_wallets=0,
                             total_balance=0)

@app.route('/admin/logs_rebalanceamento')
@admin_required
def admin_logs_rebalanceamento():
    """Logs de rebalanceamento"""
    try:
        # Buscar logs de rebalanceamento (implementar conforme necessário)
        logs = []  # Placeholder
        
        return render_template('admin_logs_rebalanceamento.html',
                             logs=logs)
    except Exception as e:
        logger.error(f"Erro ao carregar logs: {e}")
        return render_template('admin_logs_rebalanceamento.html',
                             logs=[])

@app.route('/prestador/excluir_convite_aceito/<int:convite_id>', methods=['POST'])
@require_prestador
def excluir_convite_aceito(convite_id):
    """Prestador exclui/recusa convite aceito"""
    try:
        user = SessionManager.get_current_user()
        convite = ConvitePrestador.query.get_or_404(convite_id)
        
        # Verificar se é o prestador correto
        if convite.nome_prestador != user.nome:
            flash('Acesso negado', 'error')
            return redirect(url_for('prestador'))
        
        # Verificar se convite pode ser excluído
        if convite.status not in ['ativo', 'aceito']:
            flash('Convite não pode ser excluído neste status', 'error')
            return redirect(url_for('prestador'))
        
        # Excluir convite
        db.session.delete(convite)
        db.session.commit()
        
        flash('Convite excluído com sucesso', 'success')
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"Erro ao excluir convite: {e}")
        flash('Erro ao excluir convite', 'error')
    
    return redirect(url_for('prestador'))

# Wallet routes
@app.route('/wallet')
@require_login
def wallet_view():
    user = User.query.get(session['user_id'])
    
    # Buscar carteira do usuário
    wallet = Wallet.query.filter_by(wallet_type=WalletType.USER, owner_id=user.id).first()
    if not wallet and user.cpf:
        wallet = Wallet.create_user_wallet(user.id, user.cpf)
        db.session.add(wallet)
        db.session.commit()
    
    # Buscar transações recentes
    recent_transactions = WalletTransaction.query.filter_by(
        user_id=user.id
    ).order_by(WalletTransaction.created_at.desc()).limit(10).all()
    
    # Estatísticas
    total_received = db.session.query(db.func.sum(WalletTransaction.amount)).filter(
        WalletTransaction.user_id == user.id,
        WalletTransaction.transaction_type == 'credit'
    ).scalar() or 0
    
    total_spent = db.session.query(db.func.sum(WalletTransaction.amount)).filter(
        WalletTransaction.user_id == user.id,
        WalletTransaction.transaction_type == 'debit'
    ).scalar() or 0
    
    return render_template('wallet_view.html',
                         user=user,
                         wallet=wallet,
                         recent_transactions=recent_transactions,
                         total_received=total_received,
                         total_spent=total_spent)

@app.route('/wallet/buy_tokens', methods=['GET', 'POST'])
@require_login
def wallet_buy_tokens():
    user = User.query.get(session['user_id'])
    
    if request.method == 'POST':
        try:
            amount_str = request.form.get('token_amount', '0')
            # Remove formatação brasileira
            amount_str = amount_str.replace('.', '').replace(',', '.')
            amount = float(amount_str)
            
            if amount <= 0:
                flash('Valor inválido', 'error')
            else:
                wallet_service = WalletService()
                success, message = wallet_service.buy_tokens(user.id, amount)
                
                if success:
                    flash(f'Compra de {amount:.2f} tokens realizada com sucesso!', 'success')
                else:
                    flash(f'Erro na compra: {message}', 'error')
                    
        except Exception as e:
            logger.error(f"Erro ao comprar tokens: {e}")
            flash('Erro ao processar compra', 'error')
        
        # Retornar para onde o usuário estava
        return_to = request.form.get('return_to')
        if return_to:
            return redirect(return_to)
        return redirect(url_for('cliente' if user.role == 'cliente' else 'prestador'))
    
    # GET - mostrar formulário
    admin_wallet = Wallet.get_or_create(wallet_type='admin', owner_id='ADMIN-MASTER-WALLET')
    return render_template('comprar_tokens.html', 
                         user=user,
                         admin_balance=admin_wallet.balance,
                         return_to=request.args.get('return_to'))

@app.route('/wallet/sell_tokens', methods=['GET', 'POST'])
@require_login
def wallet_sell_tokens():
    user = User.query.get(session['user_id'])
    
    if request.method == 'POST':
        try:
            amount_str = request.form.get('token_amount', '0')
            # Remove formatação brasileira
            amount_str = amount_str.replace('.', '').replace(',', '.')
            amount = float(amount_str)
            
            if amount <= 0:
                flash('Valor inválido', 'error')
            elif amount > user.get_saldo_tokens():
                flash('Saldo insuficiente', 'error')
            else:
                wallet_service = WalletService()
                success, message = wallet_service.sell_tokens(user.id, amount)
                
                if success:
                    flash(f'Saque de {amount:.2f} tokens solicitado com sucesso!', 'success')
                else:
                    flash(f'Erro no saque: {message}', 'error')
                    
        except Exception as e:
            logger.error(f"Erro ao vender tokens: {e}")
            flash('Erro ao processar saque', 'error')
        
        return redirect(url_for('cliente' if user.role == 'cliente' else 'prestador'))
    
    # GET - mostrar formulário
    return render_template('vender_tokens.html', user=user)

@app.route('/visualizar_os/<link_id>')
def visualizar_os(link_id):
    """Visualizar ordem de serviço por link_id"""
    ordem = OrdemServico.query.filter_by(link_id=link_id).first()
    if not ordem:
        return render_template('404.html'), 404
    
    return render_template('ordem_detail.html', ordem=ordem)

@app.route('/editar_os/<int:id>', methods=['GET', 'POST'])
@require_prestador
def editar_os(id):
    """Editar ordem de serviço"""
    user = SessionManager.get_current_user()
    ordem = OrdemServico.query.get(id)
    
    if not ordem:
        flash('Ordem não encontrada', 'error')
        return redirect(url_for('prestador'))
    
    if ordem.prestador_id != user.id:
        flash('Você não pode editar esta ordem', 'error')
        return redirect(url_for('prestador'))
    
    if ordem.status not in ['pendente', 'rascunho']:
        flash('Esta ordem não pode mais ser editada', 'error')
        return redirect(url_for('ver_ordem', ordem_id=ordem.id))
    
    if request.method == 'POST':
        try:
            ordem.descricao = request.form.get('descricao')
            ordem.valor = float(request.form.get('valor', 0))
            ordem.data_servico = datetime.strptime(request.form.get('data_servico'), '%Y-%m-%d')
            db.session.commit()
            flash('Ordem atualizada com sucesso!', 'success')
            return redirect(url_for('ver_ordem', ordem_id=ordem.id))
        except Exception as e:
            db.session.rollback()
            logger.error(f"Erro ao editar ordem: {e}")
            flash('Erro ao atualizar ordem', 'error')
    
    return render_template('editar_os.html', ordem=ordem)

@app.route('/excluir_os', methods=['POST'])
@require_prestador
def excluir_os():
    """Excluir ordem de serviço"""
    user = SessionManager.get_current_user()
    ordem_id = request.form.get('ordem_id')
    ordem = OrdemServico.query.get(ordem_id)
    
    if not ordem:
        flash('Ordem não encontrada', 'error')
        return redirect(url_for('prestador'))
    
    if ordem.prestador_id != user.id:
        flash('Você não pode excluir esta ordem', 'error')
        return redirect(url_for('prestador'))
    
    if ordem.status not in ['pendente', 'rascunho']:
        flash('Esta ordem não pode ser excluída', 'error')
        return redirect(url_for('prestador'))
    
    try:
        db.session.delete(ordem)
        db.session.commit()
        flash('Ordem excluída com sucesso!', 'success')
    except Exception as e:
        db.session.rollback()
        logger.error(f"Erro ao excluir ordem: {e}")
        flash('Erro ao excluir ordem', 'error')
    
    return redirect(url_for('prestador'))

@app.route('/cancelar_ordem', methods=['POST'])
@require_login
def cancelar_ordem():
    """Cancelar ordem de serviço"""
    user = SessionManager.get_current_user()
    ordem_id = request.form.get('ordem_id')
    ordem = OrdemServico.query.get(ordem_id)
    
    if not ordem:
        flash('Ordem não encontrada', 'error')
        return redirect(url_for('dashboard'))
    
    # Verificar permissão
    if ordem.cliente_id != user.id and ordem.prestador_id != user.id:
        flash('Você não pode cancelar esta ordem', 'error')
        return redirect(url_for('dashboard'))
    
    if ordem.status in ['finalizada', 'cancelada']:
        flash('Esta ordem não pode ser cancelada', 'error')
        return redirect(url_for('ver_ordem', ordem_id=ordem.id))
    
    try:
        ordem.status = 'cancelada'
        ordem.data_cancelamento = datetime.now()
        db.session.commit()
        flash('Ordem cancelada com sucesso!', 'success')
    except Exception as e:
        db.session.rollback()
        logger.error(f"Erro ao cancelar ordem: {e}")
        flash('Erro ao cancelar ordem', 'error')
    
    return redirect(url_for('ver_ordem', ordem_id=ordem.id))

@app.route('/recusar_os', methods=['POST'])
@require_cliente
def recusar_os():
    """Cliente recusar ordem de serviço"""
    user = SessionManager.get_current_user()
    ordem_id = request.form.get('ordem_id')
    motivo = request.form.get('motivo', '')
    
    ordem = OrdemServico.query.get(ordem_id)
    
    if not ordem:
        flash('Ordem não encontrada', 'error')
        return redirect(url_for('cliente'))
    
    if ordem.cliente_id != user.id:
        flash('Você não pode recusar esta ordem', 'error')
        return redirect(url_for('cliente'))
    
    if ordem.status != 'aguardando_aprovacao':
        flash('Esta ordem não pode ser recusada', 'error')
        return redirect(url_for('ver_ordem', ordem_id=ordem.id))
    
    try:
        ordem.status = 'recusada'
        ordem.motivo_recusa = motivo
        ordem.data_recusa = datetime.now()
        db.session.commit()
        flash('Ordem recusada!', 'info')
    except Exception as e:
        db.session.rollback()
        logger.error(f"Erro ao recusar ordem: {e}")
        flash('Erro ao recusar ordem', 'error')
    
    return redirect(url_for('cliente'))

@app.route('/contestar_servico/<int:ordem_id>', methods=['POST'])
@require_cliente
def contestar_servico(ordem_id):
    """Cliente contestar serviço finalizado"""
    user = SessionManager.get_current_user()
    motivo = request.form.get('motivo', '')
    
    ordem = OrdemServico.query.get(ordem_id)
    
    if not ordem:
        flash('Ordem não encontrada', 'error')
        return redirect(url_for('cliente'))
    
    if ordem.cliente_id != user.id:
        flash('Você não pode contestar esta ordem', 'error')
        return redirect(url_for('ver_ordem', ordem_id=ordem_id))
    
    if ordem.status != 'aguardando_confirmacao':
        flash('Esta ordem não pode ser contestada', 'error')
        return redirect(url_for('ver_ordem', ordem_id=ordem_id))
    
    try:
        ordem.status = 'em_disputa'
        ordem.motivo_contestacao = motivo
        ordem.data_contestacao = datetime.now()
        db.session.commit()
        flash('Contestação registrada! Nossa equipe irá analisar.', 'info')
    except Exception as e:
        db.session.rollback()
        logger.error(f"Erro ao contestar serviço: {e}")
        flash('Erro ao registrar contestação', 'error')
    
    return redirect(url_for('ver_ordem', ordem_id=ordem_id))

@app.route('/delete_prestador_account', methods=['POST'])
@require_prestador
def delete_prestador_account():
    """Deletar conta de prestador"""
    user = SessionManager.get_current_user()
    password = request.form.get('password')
    
    if not user.check_password(password):
        flash('Senha incorreta', 'error')
        return redirect(url_for('prestador'))
    
    try:
        # Verificar se há ordens pendentes
        ordens_pendentes = OrdemServico.query.filter_by(
            prestador_id=user.id,
            status='em_andamento'
        ).count()
        
        if ordens_pendentes > 0:
            flash('Não é possível excluir conta com ordens em andamento', 'error')
            return redirect(url_for('prestador'))
        
        # Deletar conta
        db.session.delete(user)
        db.session.commit()
        session.clear()
        flash('Conta excluída com sucesso', 'success')
        return redirect(url_for('index'))
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"Erro ao deletar conta: {e}")
        flash('Erro ao excluir conta', 'error')
        return redirect(url_for('prestador'))

# Error handlers
@app.errorhandler(404)
def not_found(error):
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return render_template('500.html'), 500

# Session configuration
@app.before_request
def before_request():
    session.permanent = True
    app.permanent_session_lifetime = timedelta(minutes=30)
    
    # Update last activity for logged-in users
    if 'user_id' in session:
        session['last_activity'] = datetime.now().isoformat()
