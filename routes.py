import logging
import uuid
from decimal import Decimal
from flask import render_template, request, redirect, url_for, session, flash, jsonify
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash
from app import app, db
from models import User, AdminUser, OrdemServico, Configuracao, ConvitePrestador
from messaging_service import messaging_service
from smart_contract_service import smart_contract_service
from services.wallet_service import WalletService
from services.transaction_processor import TransactionProcessor
from services.escrow_service import EscrowService
from wallet_models import Wallet, WalletType, EscrowStatus  # RF007: migrado de escrow_models

# Novos imports para sistema unificado de autenticação
from auth.session_manager import SessionManager
from auth.decorators import require_login, require_role, require_cliente, require_prestador, admin_required

# System version configuration
SYSTEM_VERSION = "1.0"
SYSTEM_VERSION_NAME = "Sistema Completo"

@app.context_processor
def inject_system_info():
    """Inject system version and other global info into all templates"""
    return {
        'system_version': SYSTEM_VERSION,
        'system_version_name': SYSTEM_VERSION_NAME
    }

def auto_associate_pending_orders(user):
    """Automatically associate pending orders created for this user's phone"""
    if not user.phone:
        return
    
    try:
        # Find orders created for this phone number that haven't been accepted yet
        pending_orders = OrdemServico.query.filter_by(
            cliente_phone=user.phone,
            status='pendente',
            cliente_id=None
        ).all()
        
        if pending_orders:
            # Save the first order in session for immediate processing
            session['accepting_order_id'] = pending_orders[0].id
            session['accepting_order_link'] = pending_orders[0].link_id
            
            logging.info(f"Auto-associated {len(pending_orders)} pending orders for user {user.id} with phone {user.phone}")
            
    except Exception as e:
        logging.error(f"Error auto-associating orders for user {user.id}: {e}")

# Initialize default data
def init_default_data():
    # Check if admin exists
    admin_exists = AdminUser.query.filter_by(email='admin@combinado.com').first()
    if not admin_exists:
        admin = AdminUser(
            email='admin@combinado.com',
            papel='admin'
        )
        admin.set_password('admin123')
        db.session.add(admin)
    
    # Default configurations
    configs = [
        ('taxa_transacao', '3.5', 'Taxa de transacao em percentual'),
        ('taxa_penalidade_desistencia', '10.0', 'Taxa de penalidade por desistencia em percentual'),
        ('taxa_contestacao', '15.0', 'Taxa de contestacao em percentual'),
        ('carteira_plataforma', 'wallet_address_placeholder', 'Endereco da carteira da plataforma'),
        ('mensagem_cliente', 'Bem-vindo ao Combinado! Sua transacao esta protegida.', 'Mensagem padrao para clientes')
    ]
    
    for chave, valor, descricao in configs:
        existing = Configuracao.query.filter_by(chave=chave).first()
        if not existing:
            config = Configuracao(chave=chave, valor=valor, descricao=descricao)
            db.session.add(config)
    
    try:
        db.session.commit()
        logging.info("Default data initialized")
    except Exception as e:
        db.session.rollback()
        logging.error(f"Error initializing default data: {e}")

# Initialize default data when the module is imported
with app.app_context():
    init_default_data()

# Session timeout middleware
@app.before_request
def check_session_timeout():
    """Check if user session has expired due to inactivity"""
    # Skip timeout check for static files and login/logout routes
    if request.endpoint in ['static', 'login', 'admin_login', 'logout', 'admin_logout', 'index', 'buy_tokens', 'withdraw_tokens', 'editar_os', 'excluir_os']:
        return
    
    # Check for user session timeout
    if 'user_id' in session:
        last_activity = session.get('last_activity')
        if last_activity:
            last_activity = datetime.fromisoformat(last_activity)
            if datetime.now() - last_activity > timedelta(minutes=30):
                # Session expired - clear all user data
                session.pop('user_id', None)
                session.pop('user_name', None)
                session.pop('user_email', None)
                session.pop('user_papel', None)
                session.pop('last_activity', None)
                flash('Sua sessão expirou por inatividade. Faça login novamente.', 'info')
                return redirect(url_for('login'))
        
        # Update last activity timestamp
        session['last_activity'] = datetime.now().isoformat()
        session.permanent = True
    
    # Check for admin session timeout
    if 'admin_id' in session:
        last_activity = session.get('admin_last_activity')
        if last_activity:
            last_activity = datetime.fromisoformat(last_activity)
            if datetime.now() - last_activity > timedelta(minutes=30):
                # Admin session expired
                session.pop('admin_id', None)
                session.pop('admin_email', None)
                session.pop('admin_last_activity', None)
                flash('Sua sessão administrativa expirou por inatividade. Faça login novamente.', 'info')
                return redirect(url_for('admin_login'))
        
        # Update admin last activity timestamp
        session['admin_last_activity'] = datetime.now().isoformat()
        session.permanent = True

@app.route('/')
def index():
    # PROTEÇÃO: Se admin tentar acessar, redirecionar para painel administrativo
    if 'admin_id' in session:
        return redirect(url_for('admin_dashboard'))
    
    # PROTEÇÃO ADICIONAL: Verificar se usuário logado é admin
    user = SessionManager.get_current_user()
    if user and hasattr(user, 'user_type') and user.user_type == 'admin':
        flash('Contas administrativas devem usar o painel administrativo. Redirecionando...', 'warning')
        return redirect(url_for('admin_dashboard'))
        
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    # Verificar se veio de um convite
    codigo_convite = request.args.get('convite')
    
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        # Verificar se convite veio via POST (prioritário) ou GET
        codigo_convite = request.form.get('convite') or request.args.get('convite')
        
        # Try regular user login first
        user = User.query.filter_by(email=email, active=True).first()
        if user:
            if user.check_password(password):
                session['user_id'] = user.id
                session['user_type'] = user.user_type
                session['user_name'] = user.nome
                session['last_activity'] = datetime.now().isoformat()
                session.permanent = True
                
                # Auto-associar ordens pendentes criadas para este telefone
                auto_associate_pending_orders(user)
                
                # Verificar se é o primeiro login
                session['first_login'] = not user.first_login_completed
                if not user.first_login_completed:
                    user.first_login_completed = True
                    db.session.commit()
                
                # VERIFICAR SE VEIO DE ACEITAÇÃO DE ORDEM
                redirect_after_login = session.get('redirect_after_login')
                if redirect_after_login:
                    # Limpar o redirecionamento e definir papel como cliente
                    session.pop('redirect_after_login', None)
                    session['current_role'] = 'cliente'
                    logging.info(f"LOGIN: Redirecionando usuário {user.id} para aceitação de ordem")
                    return redirect(redirect_after_login)
                
                # PROCESSAR CONVITE SE VEIO DE LINK DE CONVITE
                if codigo_convite:
                    convite = ConvitePrestador.query.filter_by(codigo_convite=codigo_convite).first()
                    if convite and convite.is_valid() and convite.status == 'ativo':
                        try:
                            # Aceitar convite automaticamente para usuário existente
                            convite.status = 'usado'
                            convite.prestador_cadastrado_id = user.id
                            convite.used_at = datetime.now()
                            
                            # GERAR ORDEM AUTOMATICAMENTE
                            import uuid
                            from datetime import timedelta
                            
                            valor_ordem = float(convite.valor_estimado) if convite.valor_estimado and convite.valor_estimado > 0 else 1.00
                            data_agendada = convite.data_agendada or (datetime.now() + timedelta(days=7))
                            
                            ordem = OrdemServico(
                                prestador_id=user.id,
                                cliente_id=convite.cliente_id,
                                descricao=convite.servico_solicitado or "Serviço solicitado via convite",
                                valor=valor_ordem,
                                data_agendada=data_agendada,
                                plataforma_envio='manual',
                                status='rascunho',  # PRÉ-ORDEM modificável pelo prestador
                                link_id=str(uuid.uuid4())[:8].upper()
                            )
                            
                            db.session.add(ordem)
                            db.session.flush()
                            
                            convite.ordem_gerada_id = ordem.id
                            db.session.commit()
                            
                            session['current_role'] = 'prestador'
                            flash(f'Convite aceito! Pré-ordem #{ordem.id} criada. Você pode modificar os detalhes antes de enviar ao cliente {convite.cliente.nome}.', 'success')
                            return redirect(url_for('prestador'))
                            
                        except Exception as e:
                            logging.error(f"Erro ao processar convite no login: {e}")
                            db.session.rollback()
                            flash('Erro ao processar convite, mas login realizado com sucesso.', 'warning')
                
                # VERIFICAR SE USUÁRIO TEM CONVITE PRESTADOR ACEITO ANTERIORMENTE
                convite_ativo = ConvitePrestador.query.filter_by(
                    prestador_cadastrado_id=user.id,
                    status='usado'
                ).first()
                
                if convite_ativo:
                    # Se tem convite ativo, ir direto para prestador
                    session['current_role'] = 'prestador'
                    return redirect(url_for('prestador'))
                
                # Definir papel inicial baseado na preferência ou tipo do usuário
                if user.is_dual():
                    # Usuário dual - usar preferência ou padrão
                    preferred = user.preferred_role or 'cliente'  # Padrão para cliente
                    session['current_role'] = preferred
                    if preferred == 'prestador':
                        return redirect(url_for('prestador'))
                    else:
                        return redirect(url_for('cliente'))
                elif user.is_prestador():
                    session['current_role'] = 'prestador'
                    return redirect(url_for('prestador'))
                elif user.is_cliente():
                    session['current_role'] = 'cliente'
                    return redirect(url_for('cliente'))
                else:
                    return redirect(url_for('dashboard'))
            else:
                flash('Senha incorreta. Verifique sua senha e tente novamente.', 'error')
        else:
            flash('Email não cadastrado. Verifique o email ou faça seu cadastro primeiro.', 'error')
    
    return render_template('login.html', codigo_convite=codigo_convite)

@app.route('/admin_login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        admin = AdminUser.query.filter_by(email=email, active=True).first()
        if admin:
            if admin.check_password(password):
                session['admin_id'] = admin.id
                session['admin_email'] = admin.email
                session['admin_papel'] = admin.papel
                session['admin_last_activity'] = datetime.now().isoformat()
                session.permanent = True
                
                return redirect(url_for('admin_dashboard'))
            else:
                flash('Senha incorreta. Verifique sua senha e tente novamente.', 'error')
        else:
            flash('Email de administrador não cadastrado.', 'error')
    
    return render_template('login.html', admin_mode=True)

@app.route('/convite/<codigo>')
def convite_prestador(codigo):
    """Página pública do convite para prestador"""
    convite = ConvitePrestador.query.filter_by(codigo_convite=codigo).first_or_404()
    
    if not convite.is_valid():
        return render_template('convite_expirado.html', convite=convite)
    
    return render_template('convite_prestador.html', convite=convite)

@app.route('/recusar_convite/<codigo>', methods=['POST'])
def recusar_convite(codigo):
    """Handle invitation refusal"""
    convite = ConvitePrestador.query.filter_by(codigo_convite=codigo).first()
    
    if not convite:
        flash('Convite não encontrado', 'error')
        return redirect(url_for('index'))
    
    if convite.status != 'ativo':
        flash('Este convite não pode mais ser modificado', 'error')
        return redirect(url_for('convite_prestador', codigo=codigo))
    
    try:
        # Update invitation status to refused
        convite.status = 'recusado'
        db.session.commit()
        
        flash('Convite recusado com sucesso', 'success')
        return render_template('convite_recusado.html', convite=convite)
        
    except Exception as e:
        db.session.rollback()
        logging.error(f"Error refusing invitation: {e}")
        flash('Erro ao recusar convite', 'error')
        return redirect(url_for('convite_prestador', codigo=codigo))

@app.route('/register', methods=['GET', 'POST'])
def register():
    # Verificar se veio de um convite
    codigo_convite = request.args.get('convite')
    tipo_forcado = request.args.get('tipo')
    nome_sugerido = request.args.get('nome', '')
    telefone_sugerido = request.args.get('telefone', '')
    
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password')
        phone = request.form.get('phone')
        nome = request.form.get('nome')
        cpf = request.form.get('cpf', '').strip()
        user_type = request.form.get('user_type', 'cliente')
        chave_pix = request.form.get('chave_pix') or None
        codigo_convite = request.form.get('codigo_convite')  # Campo hidden
        form_preferred_role = request.form.get('preferred_role', 'cliente')  # Papel escolhido no formulário
        
        # Validate required fields
        if not email:
            flash('Email é obrigatório', 'error')
            return render_template('register.html')
            
        if not phone:
            flash('Telefone é obrigatório', 'error')
            return render_template('register.html')
        
        # Validar força da senha
        if not password or len(password) < 8:
            flash('Senha deve ter pelo menos 8 caracteres', 'error')
            return render_template('register.html')
        
        # Verificar se senha tem pelo menos um número e uma letra
        if not any(c.isdigit() for c in password) or not any(c.isalpha() for c in password):
            flash('Senha deve conter pelo menos uma letra e um número', 'error')
            return render_template('register.html')
        
        # Validate CPF
        if not cpf:
            flash('CPF é obrigatório para criar sua carteira digital', 'error')
            return render_template('register.html')
        
        # Clean CPF and validate format
        cpf_clean = ''.join(filter(str.isdigit, cpf))
        if len(cpf_clean) != 11:
            flash('CPF deve ter 11 dígitos', 'error')
            return render_template('register.html')
        
        # Validação completa de CPF com cálculo dos dígitos verificadores
        def validate_cpf(cpf_num):
            # Verifica se todos os dígitos são iguais
            if len(set(cpf_num)) == 1:
                return False
            
            # Calcula o primeiro dígito verificador
            sum_digit = 0
            for i in range(9):
                sum_digit += int(cpf_num[i]) * (10 - i)
            
            digit1 = 11 - (sum_digit % 11)
            if digit1 >= 10:
                digit1 = 0
                
            if digit1 != int(cpf_num[9]):
                return False
            
            # Calcula o segundo dígito verificador
            sum_digit = 0
            for i in range(10):
                sum_digit += int(cpf_num[i]) * (11 - i)
            
            digit2 = 11 - (sum_digit % 11)
            if digit2 >= 10:
                digit2 = 0
                
            if digit2 != int(cpf_num[10]):
                return False
            
            return True
        
        # Validar CPF com algoritmo completo
        if not validate_cpf(cpf_clean):
            flash('CPF inválido', 'error')
            return render_template('register.html')
        
        # Todos os usuários são dual independente de convite
        user_type = 'dual'
        
        # Validate PIX key for all users (required to receive funds)
        if not chave_pix:
            flash('Chave PIX é obrigatória para receber fundos na plataforma', 'error')
            return render_template('register.html', 
                                 codigo_convite=codigo_convite,
                                 nome_sugerido=nome_sugerido,
                                 telefone_sugerido=telefone_sugerido)
        
        # Check if phone already exists
        existing_user = User.query.filter_by(phone=phone).first()
        if existing_user:
            flash('Telefone já cadastrado', 'error')
            return render_template('register.html')
        
        # Check if email already exists
        existing_email = User.query.filter_by(email=email).first()
        if existing_email:
            flash('Email já cadastrado', 'error')
            return render_template('register.html')
        
        # Check if CPF already exists
        existing_cpf = User.query.filter_by(cpf=cpf_clean).first()
        if existing_cpf:
            flash('CPF já cadastrado no sistema', 'error')
            return render_template('register.html')
        
        # Determinar papel preferido baseado no contexto do cadastro
        preferred_role = form_preferred_role  # Usar escolha do formulário por padrão
        
        # Se cadastrou via convite prestador, forçar prestador
        if codigo_convite:
            convite = ConvitePrestador.query.filter_by(codigo_convite=codigo_convite).first()
            if convite and convite.is_valid():
                preferred_role = 'prestador'
        
        # Se cadastrou via link de ordem, forçar cliente
        if session.get('accepting_order_id'):
            preferred_role = 'cliente'
        
        # Create user - TODOS os usuários são dual (podem alternar entre cliente e prestador)
        user = User(
            email=email,
            phone=phone,
            cpf=cpf_clean,  # CPF limpo (apenas números)
            user_type='dual',  # Sempre dual - todos podem ser cliente E prestador
            nome=nome,
            chave_pix=chave_pix,
            preferred_role=preferred_role  # Define papel inicial baseado no contexto
        )
        user.set_password(password)
        
        try:
            db.session.add(user)
            db.session.flush()  # Para obter o ID do usuário
            
            # Carteira digital será criada automaticamente quando necessário
            
            # Criar carteira digital com CPF
            wallet, wallet_msg = user.create_wallet()
            if not wallet:
                db.session.rollback()
                flash(f'Erro ao criar carteira digital: {wallet_msg}', 'error')
                return render_template('register.html')
            
            # COMMIT USUÁRIO PRIMEIRO - CRÍTICO para foreign keys
            db.session.commit()
            
            # Processar convite APÓS usuário estar commitado
            ordem_criada = False
            if codigo_convite:
                convite = ConvitePrestador.query.filter_by(codigo_convite=codigo_convite).first()
                if convite and convite.is_valid():
                    try:
                        # Marcar convite como usado
                        convite.status = 'usado'
                        convite.prestador_cadastrado_id = user.id
                        convite.used_at = datetime.now()
                        
                        # GERAR ORDEM AUTOMATICAMENTE - SEMPRE criar ordem, com ou sem valor
                        import uuid
                        from datetime import timedelta
                        
                        # Se cliente especificou valor, usar ele. Senão, usar 1.00 como padrão mínimo
                        valor_ordem = float(convite.valor_estimado) if convite.valor_estimado and convite.valor_estimado > 0 else 1.00
                        
                        # Data agendada padrão se não especificada
                        data_agendada = convite.data_agendada or (datetime.now() + timedelta(days=7))
                        
                        # Criar ordem automaticamente com campos corretos
                        ordem = OrdemServico(
                            prestador_id=user.id,  # Usuário já existe no banco
                            cliente_id=convite.cliente_id,
                            descricao=convite.servico_solicitado or "Serviço solicitado via convite",
                            valor=valor_ordem,
                            data_agendada=data_agendada,
                            plataforma_envio='manual',  # Ordem gerada por convite
                            status='rascunho',  # PRÉ-ORDEM modificável pelo prestador
                            link_id=str(uuid.uuid4())[:8].upper()  # Gerar ID único
                        )
                        
                        db.session.add(ordem)
                        db.session.flush()  # Para obter o ID da ordem
                        
                        # Associar ordem ao convite
                        convite.ordem_gerada_id = ordem.id
                        db.session.commit()
                        
                        ordem_criada = True
                        if convite.valor_estimado and convite.valor_estimado > 0:
                            flash(f'Convite aceito! Pré-ordem #{ordem.id} criada para cliente {convite.cliente.nome}. Você pode modificar os detalhes antes de enviar (valor atual: R$ {valor_ordem:.2f}).', 'success')
                        else:
                            flash(f'Convite aceito! Pré-ordem #{ordem.id} criada para cliente {convite.cliente.nome}. Defina o valor e modifique conforme necessário antes de enviar.', 'success')
                        
                    except Exception as e:
                        logging.error(f"Erro ao criar ordem automática do convite: {e}")
                        import traceback
                        traceback.print_exc()
                        db.session.rollback()
                        flash(f'Convite aceito! Para gerar a ordem de serviço solicitada por {convite.cliente.nome}, acesse sua área do prestador.', 'info')
            
            session['user_id'] = user.id
            session['user_type'] = user.user_type
            session['user_name'] = user.nome
            session['last_activity'] = datetime.now().isoformat()
            session.permanent = True
            
            # Definir papel inicial baseado no contexto
            if preferred_role:
                SessionManager.switch_role(preferred_role)
            else:
                SessionManager.switch_role('cliente')  # Padrão
            
            # Auto-associar ordens pendentes criadas para este telefone
            auto_associate_pending_orders(user)
            
            flash('Cadastro realizado com sucesso! Você pode atuar tanto como cliente quanto como prestador.', 'success')
            
            # Check if this is registration from order invitation (cliente)
            order_id_from_session = session.get('accepting_order_id')
            logging.info(f"=== REGISTER: Verificando ordem pendente - order_id: {order_id_from_session}")
            
            if order_id_from_session:
                # Usuário se cadastrou via link de ordem como cliente
                logging.info(f"REGISTER: Redirecionando para order_acceptance_page com ordem #{order_id_from_session}")
                return redirect(url_for('order_acceptance_page'))
                
            # Se cadastrou via convite prestador, ir direto para prestador
            if codigo_convite:
                convite = ConvitePrestador.query.filter_by(codigo_convite=codigo_convite).first()
                if convite and convite.status == 'usado':
                    return redirect(url_for('prestador'))
            
            # Redirecionar direto para o dashboard do papel escolhido
            if preferred_role == 'prestador':
                return redirect(url_for('prestador'))
            else:
                return redirect(url_for('cliente'))
        except Exception as e:
            db.session.rollback()
            flash('Erro ao criar conta', 'error')
            logging.error(f"Error creating user: {e}")
    
    return render_template('register.html', 
                         codigo_convite=codigo_convite,
                         tipo_forcado=tipo_forcado,
                         nome_sugerido=nome_sugerido,
                         telefone_sugerido=telefone_sugerido)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

@app.route('/switch_role')
@app.route('/switch_role/<role>')
@require_login
def switch_role(role=None):
    """Alternar entre papéis de cliente e prestador"""
    user = SessionManager.get_current_user()
    
    # Todos os usuários podem alternar papéis (todos são dual)
    if not user:
        flash('Usuário não encontrado', 'error')
        return redirect(url_for('dashboard'))
    
    # Se o papel foi especificado na URL
    if role:
        if role == 'prestador':
            SessionManager.switch_role('prestador')
            flash('Agora você está atuando como Prestador de Serviço!', 'success')
            return redirect(url_for('prestador'))
        elif role == 'cliente':
            SessionManager.switch_role('cliente')
            flash('Agora você está atuando como Cliente!', 'success')
            return redirect(url_for('cliente'))
        else:
            flash('Papel inválido', 'error')
            return redirect(url_for('select_role'))
    
    # Se não foi especificado, alternar para o oposto do atual
    current_role = SessionManager.get_current_role()
    
    if current_role == 'cliente':
        new_role = 'prestador'
        SessionManager.switch_role('prestador')
        flash('Agora você está atuando como Prestador de Serviço!', 'success')
        return redirect(url_for('prestador'))
    else:
        new_role = 'cliente'
        SessionManager.switch_role('cliente')
        flash('Agora você está atuando como Cliente!', 'success')
        return redirect(url_for('cliente'))

@app.route('/dashboard')
@require_login
def dashboard():
    # PROTEÇÃO: Se admin tentar acessar, redirecionar para painel administrativo
    if 'admin_id' in session:
        return redirect(url_for('admin_dashboard'))
    
    # PROTEÇÃO ADICIONAL: Verificar se usuário logado é admin
    user = SessionManager.get_current_user()
    if user and hasattr(user, 'user_type') and user.user_type == 'admin':
        flash('Contas administrativas devem usar o painel administrativo. Redirecionando...', 'warning')
        return redirect(url_for('admin_dashboard'))
        
    user = SessionManager.get_current_user()
    current_role = SessionManager.get_current_role()
    
    # Clear first_login flag after showing dashboard
    if session.get('first_login'):
        session.pop('first_login', None)
    
    # Para usuários duais, redirecionar baseado no papel atual
    if user.user_type == 'dual':
        if current_role == 'prestador':
            return redirect(url_for('prestador'))
        elif current_role == 'cliente':
            return redirect(url_for('cliente'))
        else:
            # Se não há papel definido, ir para seleção
            return redirect(url_for('select_role'))
    elif user.user_type == 'prestador':
        return redirect(url_for('prestador'))
    elif user.user_type == 'cliente':
        return redirect(url_for('cliente'))
    
    return render_template('dashboard.html')

@app.route('/select_role')
@require_login
def select_role():
    """Página para usuários duais selecionarem papel atual"""
    user = SessionManager.get_current_user()
    if not user or not user.is_dual():
        return redirect(url_for('dashboard'))
    
    return render_template('select_role.html', user=user)


@app.route('/prestador')
@require_prestador
def prestador():
    user = SessionManager.get_current_user()
    user_id = user.id
    
    # Separar pré-ordens (rascunho) das ordens enviadas
    pre_ordens = OrdemServico.query.filter_by(prestador_id=user_id, status='rascunho').order_by(OrdemServico.created_at.desc()).all()
    orders = OrdemServico.query.filter_by(prestador_id=user_id).filter(OrdemServico.status != 'rascunho').order_by(OrdemServico.created_at.desc()).all()
    
    # Get accepted invitations that haven't generated orders yet
    convites_aceitos = ConvitePrestador.query.filter_by(
        prestador_cadastrado_id=user_id, 
        status='usado',
        ordem_gerada_id=None
    ).order_by(ConvitePrestador.used_at.desc()).all()
    
    # Calculate financial totals
    total_servicos = len([o for o in orders if o.status == 'finalizado'])
    total_faturamento = sum([float(o.valor) for o in orders if o.status == 'finalizado'])
    total_taxas_pagas = sum([float(o.taxa_paga or 0) for o in orders if o.status == 'finalizado'])
    
    # Adicionar penalidades pagas por este prestador (cancelamento + contestação)
    from wallet_models import WalletTransaction
    prestador_wallet = WalletService.get_user_wallet(user_id)
    if prestador_wallet:
        # Penalidades de cancelamento
        penalidades_cancelamento = db.session.query(db.func.sum(WalletTransaction.amount)).filter(
            WalletTransaction.from_wallet_id == prestador_wallet.id,
            WalletTransaction.description.like('%Penalidade por cancelamento%'),
            WalletTransaction.transaction_type == 'transfer_from_guarantee'
        ).scalar() or 0
        
        # Penalidades de contestação perdida
        penalidades_contestacao = db.session.query(db.func.sum(WalletTransaction.amount)).filter(
            WalletTransaction.from_wallet_id == prestador_wallet.id,
            WalletTransaction.description.like('%Penalidade por contestação%'),
            WalletTransaction.transaction_type == 'transfer_from_guarantee'
        ).scalar() or 0
        
        total_penalidades = float(penalidades_cancelamento) + float(penalidades_contestacao)
        total_taxas_pagas += total_penalidades
    
    total_recebido = sum([float(o.valor_recebido or 0) for o in orders if o.status == 'finalizado'])
    
    financial_data = {
        'total_servicos': total_servicos,
        'total_faturamento': total_faturamento,
        'total_taxas_pagas': total_taxas_pagas,
        'total_recebido': total_recebido
    }
    
    # Token information
    saldo_tokens = user.get_saldo_tokens()
    saldo_garantia = user.get_saldo_garantia()
    total_tokens = user.get_total_tokens()
    
    # Get recent token transactions (last 20)
    # Get wallet transactions
    from wallet_models import WalletTransaction
    wallet = WalletService.get_user_wallet(user.id)
    token_transactions = []
    if wallet:
        token_transactions = WalletTransaction.query.filter(
            (WalletTransaction.from_wallet_id == wallet.id) | 
            (WalletTransaction.to_wallet_id == wallet.id)
        ).order_by(WalletTransaction.created_at.desc()).limit(20).all()
    
    # Adicionar informações de taxas para cálculos corretos
    from services.tax_calculator import TaxCalculator
    tax_rates = TaxCalculator.get_current_rates()
    
    return render_template('prestador.html', orders=orders, pre_ordens=pre_ordens, user=user, financial_data=financial_data, 
                         saldo_tokens=saldo_tokens, saldo_garantia=saldo_garantia, total_tokens=total_tokens,
                         token_transactions=token_transactions, convites_aceitos=convites_aceitos, tax_rates=tax_rates)

@app.route('/enviar_ordem_cliente/<int:ordem_id>', methods=['POST'])
@require_prestador
def enviar_ordem_cliente(ordem_id):
    """Prestador finaliza pré-ordem e envia ao cliente"""
    user = SessionManager.get_current_user()
    
    # Verificar se ordem existe e é do prestador
    ordem = OrdemServico.query.filter_by(
        id=ordem_id,
        prestador_id=user.id,
        status='rascunho'
    ).first()
    
    if not ordem:
        flash('Pré-ordem não encontrada ou já foi enviada', 'error')
        return redirect(url_for('prestador'))
    
    try:
        # Mudar status de rascunho para pendente (aguardando cliente)
        ordem.status = 'pendente'
        db.session.commit()
        
        # TODO: Aqui seria ideal enviar notificação ao cliente (WhatsApp, email, etc)
        
        cliente = ordem.cliente
        flash(f'Ordem #{ordem.id} enviada para o cliente {cliente.nome}! Aguardando aceitação.', 'success')
        
        return redirect(url_for('prestador'))
        
    except Exception as e:
        logging.error(f"Erro ao enviar ordem ao cliente: {e}")
        db.session.rollback()
        flash('Erro ao enviar ordem ao cliente', 'error')
        return redirect(url_for('prestador'))

@app.route('/gerar_ordem_convite/<int:convite_id>', methods=['POST'])
@require_prestador
def gerar_ordem_convite(convite_id):
    """Gerar ordem de serviço a partir de convite aceito"""
    user = SessionManager.get_current_user()
    
    # Verificar se convite existe e pertence ao prestador
    convite = ConvitePrestador.query.filter_by(
        id=convite_id,
        prestador_cadastrado_id=user.id,
        status='usado',
        ordem_gerada_id=None
    ).first()
    
    if not convite:
        flash('Convite não encontrado ou já processado', 'error')
        return redirect(url_for('prestador'))
    
    # Verificar se cliente especificou valor
    if not convite.valor_estimado or convite.valor_estimado <= 0:
        flash('Este convite não pode gerar ordem pois o cliente não especificou um valor válido. Entre em contato com o cliente.', 'error')
        return redirect(url_for('prestador'))
    
    # Calcular valor do serviço
    valor_servico = float(convite.valor_estimado)
    
    try:
        # Calcular tokens de garantia necessários usando nova configuração
        taxa_bloqueio_config = Configuracao.query.filter_by(chave='taxa_bloqueio_garantia').first()
        
        if taxa_bloqueio_config and taxa_bloqueio_config.valor:
            # Use specific guarantee blocking rate
            taxa_bloqueio = float(taxa_bloqueio_config.valor) / 100
            tokens_garantia_necessarios = valor_servico * taxa_bloqueio
        else:
            # Fallback to old calculation method
            taxa_desistencia_config = Configuracao.query.filter_by(chave='taxa_penalidade_desistencia').first()
            taxa_servico_config = Configuracao.query.filter_by(chave='taxa_transacao').first()
            
            taxa_desistencia = float(taxa_desistencia_config.valor) / 100 if taxa_desistencia_config else 0.10
            taxa_servico = float(taxa_servico_config.valor) / 100 if taxa_servico_config else 0.035
            
            valor_taxa_desistencia = valor_servico * taxa_desistencia
            valor_taxa_servico = valor_servico * taxa_servico
            tokens_garantia_necessarios = max(valor_taxa_desistencia, valor_taxa_servico)
        
        # Verificar se prestador tem tokens suficientes para garantia
        if not user.has_sufficient_tokens(tokens_garantia_necessarios):
            flash(f'Tokens insuficientes! Você precisa de pelo menos {tokens_garantia_necessarios:.2f} tokens para cobrir as taxas. Saldo atual: {user.get_saldo_tokens():.2f} tokens.', 'error')
            return redirect(url_for('prestador'))
        
        # Gerar link_id único para a ordem
        import uuid
        link_id = str(uuid.uuid4())[:8].upper()
        
        # Criar ordem de serviço com todos os campos necessários
        nova_ordem = OrdemServico(
            cliente_id=convite.cliente_id,
            prestador_id=user.id,
            cliente_phone=convite.cliente.phone,  # Telefone do cliente que criou o convite
            descricao=convite.servico_solicitado,
            valor=valor_servico,
            data_agendada=convite.data_agendada or datetime.now() + timedelta(days=7),
            plataforma_envio='manual',  # Ordem gerada por convite
            status='pendente',
            link_id=link_id
        )
        
        db.session.add(nova_ordem)
        db.session.flush()  # Obter ID da ordem sem commit
        
        # RF005: Bloquear tokens como garantia usando WalletService
        from services.wallet_service import WalletService
        user_wallet = WalletService.get_user_wallet(user.id)
        if not user_wallet:
            flash('❌ Carteira do usuário não encontrada', 'error')
            return redirect(url_for('prestador_dashboard'))
        
        success_bloqueio, msg_bloqueio = WalletService.lock_funds(
            user_wallet,
            tokens_garantia_necessarios,
            f'Garantia para taxas - OS #{nova_ordem.id}',
            nova_ordem.id
        )
        
        if not success_bloqueio:
            flash(f'❌ Erro ao bloquear garantia: {msg_bloqueio}', 'error')
            return redirect(url_for('prestador_dashboard'))
        
        saldo_apos_bloqueio = WalletService.get_balance(user.id)
        
        # Associar ordem ao convite
        convite.ordem_gerada_id = nova_ordem.id
        db.session.commit()
        
        flash(f'Ordem de serviço gerada com sucesso! Valor: R$ {valor_servico:.2f}', 'success')
        
    except Exception as e:
        db.session.rollback()
        logging.error(f"Error generating order from invitation: {e}")
        flash('Erro ao gerar ordem de serviço', 'error')
    
    return redirect(url_for('prestador'))

@app.route('/excluir_convite_aceito/<int:convite_id>', methods=['POST'])
@require_prestador
def excluir_convite_aceito(convite_id):
    """Prestador exclui convite aceito para poder criar ordem própria"""
    user = SessionManager.get_current_user()
    
    # Verificar se convite existe e pertence ao prestador
    convite = ConvitePrestador.query.filter_by(
        id=convite_id,
        prestador_cadastrado_id=user.id,
        status='usado',
        ordem_gerada_id=None  # Só pode excluir se não gerou ordem ainda
    ).first()
    
    if not convite:
        flash('Convite não encontrado ou já processado', 'error')
        return redirect(url_for('prestador'))
    
    try:
        # Excluir o convite
        db.session.delete(convite)
        db.session.commit()
        
        flash('Convite excluído com sucesso! Agora você pode criar uma ordem própria para este cliente.', 'success')
        
    except Exception as e:
        db.session.rollback()
        logging.error(f"Error deleting accepted invitation: {e}")
        flash('Erro ao excluir convite', 'error')
    
    return redirect(url_for('prestador'))

@app.route('/definir_valor_convite/<int:convite_id>', methods=['POST'])
@require_prestador
def definir_valor_convite(convite_id):
    """Prestador define valor e descrição para convite que cliente não especificou"""
    user = SessionManager.get_current_user()
    
    # Verificar se convite existe e pertence ao prestador
    convite = ConvitePrestador.query.filter_by(
        id=convite_id,
        prestador_cadastrado_id=user.id,
        status='usado',
        ordem_gerada_id=None
    ).first()
    
    if not convite:
        flash('Convite não encontrado ou já processado', 'error')
        return redirect(url_for('prestador'))
    
    try:
        # Obter dados do formulário
        descricao = request.form.get('descricao', '').strip()
        valor_str = request.form.get('valor', '').strip()
        data_agendada_str = request.form.get('data_agendada', '').strip()
        
        if not descricao or not valor_str:
            flash('Descrição e valor são obrigatórios', 'error')
            return redirect(url_for('prestador'))
        
        # Validar e converter valor
        try:
            # CORREÇÃO: Tratar valores formatados em português
            valor_limpo = valor_str.replace('.', '').replace(',', '.')
            valor = float(valor_limpo)
            if valor <= 0:
                flash('Valor deve ser maior que zero', 'error')
                return redirect(url_for('prestador'))
        except ValueError:
            flash('Valor inválido', 'error')
            return redirect(url_for('prestador'))
        
        # Processar data agendada se fornecida
        data_agendada_dt = None
        if data_agendada_str:
            try:
                data_agendada_dt = datetime.strptime(data_agendada_str, '%Y-%m-%dT%H:%M')
            except ValueError:
                flash('Data agendada inválida', 'error')
                return redirect(url_for('prestador'))
        
        # Atualizar convite com dados definidos pelo prestador
        convite.servico_solicitado = descricao
        convite.valor_estimado = valor
        if data_agendada_dt:
            convite.data_agendada = data_agendada_dt
        
        db.session.commit()
        
        flash(f'Valor de R$ {valor:.2f} e descrição definidos com sucesso! Agora você pode gerar a ordem.', 'success')
        
    except Exception as e:
        db.session.rollback()
        logging.error(f"Error defining value for invitation: {e}")
        flash('Erro ao definir valor para o convite', 'error')
    
    return redirect(url_for('prestador'))

@app.route('/cliente/criar_convite', methods=['GET', 'POST'])
@require_login
def cliente_criar_convite():
    """Cliente cria convite para prestador se cadastrar"""
    user = SessionManager.get_current_user()
    
    # No sistema Combinado, qualquer usuário pode criar convites para contratar serviços
    # Quando um prestador cria convite, está atuando como cliente naquele momento
    
    if request.method == 'POST':
        nome_prestador = request.form.get('nome_prestador', '').strip()
        telefone_prestador = request.form.get('telefone_prestador', '').strip()
        servico_solicitado = request.form.get('servico_solicitado', '').strip()
        valor_estimado = request.form.get('valor_estimado', '').strip()
        data_agendada_str = request.form.get('data_agendada', '').strip()
        
        # Validações
        if not nome_prestador or not telefone_prestador or not servico_solicitado:
            flash('Nome, telefone do prestador e descrição do serviço são obrigatórios', 'error')
            return render_template('cliente_criar_convite.html')
        
        try:
            # Processar valor estimado
            valor_estimado_float = None
            if valor_estimado:
                # CORREÇÃO: Tratar valores formatados em português
                valor_limpo = valor_estimado.replace('.', '').replace(',', '.')
                valor_estimado_float = float(valor_limpo)
            
            # Processar data agendada
            data_agendada_dt = None
            if data_agendada_str:
                data_agendada_dt = datetime.strptime(data_agendada_str, '%Y-%m-%dT%H:%M')
            
            # Gerar código único para o convite
            import uuid
            codigo_convite = str(uuid.uuid4())[:8].upper()
            
            # Data de expiração (30 dias a partir de agora)
            data_expiracao = datetime.now() + timedelta(days=30)
            
            # Criar convite
            convite = ConvitePrestador(
                cliente_id=user.id,
                codigo_convite=codigo_convite,
                nome_prestador=nome_prestador,
                telefone_prestador=telefone_prestador,
                servico_solicitado=servico_solicitado,
                valor_estimado=valor_estimado_float,
                data_agendada=data_agendada_dt,
                data_expiracao=data_expiracao
            )
            
            db.session.add(convite)
            db.session.commit()
            
            flash(f'Convite criado com sucesso! Código: {codigo_convite}', 'success')
            return redirect(url_for('cliente_ver_convite', codigo=codigo_convite))
            
        except Exception as e:
            db.session.rollback()
            flash('Erro ao criar convite. Verifique os dados informados.', 'error')
            logging.error(f"Error creating invite: {e}")
    
    return render_template('cliente_criar_convite.html')

@app.route('/cliente/convite/<codigo>')
@require_login
def cliente_ver_convite(codigo):
    """Exibe detalhes do convite criado pelo cliente"""
    user = SessionManager.get_current_user()
    convite = ConvitePrestador.query.filter_by(codigo_convite=codigo, cliente_id=user.id).first_or_404()
    
    # Criar link completo do convite
    link_convite = url_for('convite_prestador', codigo=codigo, _external=True)
    
    return render_template('cliente_ver_convite.html', convite=convite, link_convite=link_convite)

@app.route('/cliente/convites')
@require_login
def cliente_listar_convites():
    """Lista todos os convites criados pelo usuário"""
    user = SessionManager.get_current_user()
    convites = ConvitePrestador.query.filter_by(cliente_id=user.id).order_by(ConvitePrestador.created_at.desc()).all()
    
    return render_template('cliente_listar_convites.html', convites=convites)

@app.route('/cliente')
@require_cliente
def cliente():
    user = SessionManager.get_current_user()
    user_id = user.id
    
    # Ordens já aceitas pelo cliente
    orders = OrdemServico.query.filter_by(cliente_id=user_id).order_by(OrdemServico.created_at.desc()).all()
    
    # Ordens pendentes de aceitação (cliente recebeu link mas ainda não aceitou)
    # Buscar por orders que estão na sessão ou que foram criadas para este phone
    pending_orders = []
    
    # 1. Ordem na sessão (usuário acessou via link)
    if 'accepting_order_id' in session:
        pending_order = OrdemServico.query.get(session['accepting_order_id'])
        if pending_order and pending_order.status == 'pendente':
            pending_orders.append(pending_order)
    
    # 2. Ordens criadas para o telefone deste usuário (quando ele não estava cadastrado)
    if user.phone:
        phone_orders = OrdemServico.query.filter_by(
            cliente_phone=user.phone, 
            status='pendente', 
            cliente_id=None  # Ainda não foi aceita por ninguém
        ).all()
        for order in phone_orders:
            if order not in pending_orders:  # Evitar duplicatas
                pending_orders.append(order)
    
    # 3. Ordens criadas por convite para este cliente específico (com cliente_id definido)
    direct_orders = OrdemServico.query.filter_by(
        cliente_id=user.id,
        status='pendente'  # Ordens pendentes diretas para este cliente
    ).all()
    for order in direct_orders:
        if order not in pending_orders:  # Evitar duplicatas
            pending_orders.append(order)
    
    return render_template('cliente.html', 
                         orders=orders, 
                         pending_orders=pending_orders,
                         user=user)

@app.route('/criar_os', methods=['GET', 'POST'])
@require_prestador
def criar_os():
    
    user = User.query.get(session['user_id'])
    if not user:
        return redirect(url_for('login'))
    
    # Verificar se está atuando como prestador
    current_role = SessionManager.get_current_role()
    if current_role != 'prestador':
        flash('Você precisa estar atuando como Prestador para criar ordens de serviço', 'warning')
        return redirect(url_for('switch_role'))
    
    if request.method == 'POST':
        prestador_id = session['user_id']
        cliente_phone = request.form.get('cliente_phone')
        descricao = request.form.get('descricao')
        valor = request.form.get('valor')
        data_agendada = request.form.get('data_agendada')
        plataforma_envio = request.form.get('plataforma_envio', 'manual')  # Default to manual
        
        try:
            # Convert datetime string to datetime object
            if data_agendada:
                data_agendada_obj = datetime.strptime(data_agendada, '%Y-%m-%dT%H:%M')
            else:
                data_agendada_obj = datetime.now() + timedelta(days=1)
            # CORREÇÃO: Tratar valores formatados em português (remover pontos de milhares e converter vírgulas)
            if valor:
                valor_limpo = valor.replace('.', '').replace(',', '.')
                valor_servico = float(valor_limpo)
            else:
                flash('Valor do serviço é obrigatório', 'error')
                return render_template('criar_os.html')
            
            # Get prestador info first
            prestador = User.query.get(prestador_id)
            
            # Calcular tokens de garantia usando a taxa configurada no admin
            taxa_bloqueio_config = Configuracao.query.filter_by(chave='taxa_bloqueio_garantia').first()
            
            if taxa_bloqueio_config and taxa_bloqueio_config.valor:
                # Usar taxa de bloqueio configurada (sem incluir contestação - isso é só para cliente)
                taxa_bloqueio = float(taxa_bloqueio_config.valor) / 100
                tokens_garantia_necessarios = valor_servico * taxa_bloqueio
            else:
                # Fallback: usar taxa de penalidade como garantia
                taxa_penalidade_config = Configuracao.query.filter_by(chave='taxa_penalidade_desistencia').first()
                taxa_penalidade = float(taxa_penalidade_config.valor) / 100 if taxa_penalidade_config else 0.10
                tokens_garantia_necessarios = valor_servico * taxa_penalidade
            
            # Check if prestador has sufficient tokens for guarantee
            if not prestador.has_sufficient_tokens(tokens_garantia_necessarios):
                flash(f'Tokens insuficientes! Você precisa de pelo menos {tokens_garantia_necessarios:.2f} tokens para cobrir as taxas. Saldo atual: {prestador.get_saldo_tokens():.2f} tokens.', 'error')
                # Add session flag to show buy tokens button
                session['show_buy_tokens_button'] = True
                session['tokens_needed'] = tokens_garantia_necessarios
                return render_template('criar_os.html')
            
            # Create the order first
            ordem = OrdemServico(
                prestador_id=prestador_id,
                cliente_phone=cliente_phone,
                descricao=descricao,
                valor=valor_servico,
                data_agendada=data_agendada_obj,
                plataforma_envio=plataforma_envio,
                link_id=str(uuid.uuid4())
            )
            
            db.session.add(ordem)
            db.session.flush()  # Get the order ID without committing
            
            # RF005: Block tokens as guarantee usando WalletService
            from services.wallet_service import WalletService
            prestador_wallet = WalletService.get_user_wallet(prestador.id)
            if not prestador_wallet:
                flash('❌ Carteira do prestador não encontrada', 'error')
                return redirect(url_for('prestador_dashboard'))
            
            success_bloqueio, msg_bloqueio = WalletService.lock_funds(
                prestador_wallet,
                tokens_garantia_necessarios,
                f'Garantia para taxas - OS #{ordem.id}',
                ordem.id
            )
            
            if not success_bloqueio:
                flash(f'❌ Erro ao bloquear garantia: {msg_bloqueio}', 'error')
                return redirect(url_for('prestador_dashboard'))
            
            saldo_apos_bloqueio = WalletService.get_balance(prestador.id)
            
            if saldo_apos_bloqueio is False:
                db.session.rollback()
                flash('Erro ao bloquear tokens de garantia. Tente novamente.', 'error')
                return render_template('criar_os.html')
            
            db.session.commit()
            
            # Generate link for client
            client_link = url_for('visualizar_os', link_id=ordem.link_id, _external=True)
            
            # Create smart contract
            contract = smart_contract_service.create_escrow_contract(ordem, prestador, cliente_phone)
            if contract:
                logging.info(f"Smart contract created: {contract['contract_id']}")
            
            # For now, messaging is disabled, just show the link
            flash(f'Ordem de Serviço criada! {tokens_garantia_necessarios:.2f} tokens bloqueados em garantia. Envie este link ao cliente: {client_link}', 'success')
            
            return redirect(url_for('prestador'))
            
        except Exception as e:
            db.session.rollback()
            flash('Erro ao criar ordem de serviço', 'error')
            logging.error(f"Error creating order: {e}")
    
    # Clear any existing buy tokens flags when accessing the form normally
    session.pop('show_buy_tokens_button', None)
    session.pop('tokens_needed', None)
    
    return render_template('criar_os.html')

@app.route('/editar_os/<int:id>', methods=['GET', 'POST'])
@require_prestador
def editar_os(id):
    
    # Check current role instead of user_type for role-switching support
    user = User.query.get(session['user_id'])
    current_role = SessionManager.get_current_role()
    
    if current_role != 'prestador':
        flash('Você precisa estar no papel de Prestador para editar ordens', 'warning')
        return redirect(url_for('cliente'))
    
    ordem = OrdemServico.query.get_or_404(id)
    
    # Check if order belongs to current user
    if ordem.prestador_id != session['user_id']:
        flash('Acesso negado', 'error')
        return redirect(url_for('prestador'))
    
    # Allow editing draft orders (rascunho) and pending orders
    if ordem.status not in ['pendente', 'rascunho']:
        flash('Apenas ordens pendentes ou em rascunho podem ser editadas', 'error')
        return redirect(url_for('prestador'))
    
    if request.method == 'POST':
        try:
            # Guardar valor antigo para calcular diferença
            valor_antigo = float(ordem.valor)
            
            ordem.cliente_phone = request.form.get('cliente_phone')
            ordem.descricao = request.form.get('descricao')
            # CORREÇÃO: Tratar valores formatados em português (remover pontos de milhares e converter vírgulas)
            valor_form = request.form.get('valor')
            if valor_form:
                valor_limpo = valor_form.replace('.', '').replace(',', '.')
                valor_novo = float(valor_limpo)
                ordem.valor = valor_novo
            else:
                flash('Valor é obrigatório', 'error')
                return render_template('editar_os.html', ordem=ordem)
            
            data_agendada_str = request.form.get('data_agendada')
            if data_agendada_str:
                ordem.data_agendada = datetime.strptime(data_agendada_str, '%Y-%m-%dT%H:%M')
            else:
                ordem.data_agendada = datetime.now() + timedelta(days=1)
            
            # Se o valor mudou, ajustar o bloqueio de garantia
            if valor_novo != valor_antigo:
                prestador = User.query.get(ordem.prestador_id)
                
                # Calcular taxa de bloqueio
                taxa_bloqueio_config = Configuracao.query.filter_by(chave='taxa_bloqueio_garantia').first()
                taxa_bloqueio = float(taxa_bloqueio_config.valor) / 100 if taxa_bloqueio_config else 0.15
                
                # Calcular garantias antiga e nova
                garantia_antiga = valor_antigo * taxa_bloqueio
                garantia_nova = valor_novo * taxa_bloqueio
                diferenca_garantia = garantia_nova - garantia_antiga
                
                if diferenca_garantia > 0:
                    # Precisa bloquear mais tokens
                    if not prestador.has_sufficient_tokens(diferenca_garantia):
                        flash(f'Tokens insuficientes! Você precisa de mais {diferenca_garantia:.2f} tokens para o novo valor. Saldo disponível: {prestador.get_saldo_tokens():.2f} tokens.', 'error')
                        db.session.rollback()
                        return render_template('editar_os.html', ordem=ordem)
                    
                    # RF005: Bloquear tokens adicionais usando WalletService
                    from services.wallet_service import WalletService
                    prestador_wallet = WalletService.get_user_wallet(prestador.id)
                    if prestador_wallet:
                        WalletService.lock_funds(
                            prestador_wallet,
                            diferenca_garantia,
                            f'Ajuste de garantia por edição (aumento) - OS #{ordem.id}',
                            ordem.id
                        )
                    flash(f'Valor atualizado! {diferenca_garantia:.2f} tokens adicionais bloqueados em garantia.', 'info')
                    
                elif diferenca_garantia < 0:
                    # Liberar tokens excedentes
                    tokens_a_liberar = abs(diferenca_garantia)
                    prestador.release_tokens_guarantee(
                        tokens_a_liberar,
                        f'Ajuste de garantia por edição (redução) - OS #{ordem.id}',
                        ordem.id
                    )
                    flash(f'Valor atualizado! {tokens_a_liberar:.2f} tokens liberados da garantia.', 'info')
            
            db.session.commit()
            flash('Ordem de serviço atualizada com sucesso!', 'success')
            return redirect(url_for('prestador'))
            
        except Exception as e:
            db.session.rollback()
            flash('Erro ao atualizar ordem de serviço', 'error')
            logging.error(f"Error updating order: {e}")
    
    return render_template('editar_os.html', ordem=ordem)

@app.route('/excluir_os', methods=['POST'])
@require_prestador
def excluir_os():
    
    # Check current role instead of user_type for role-switching support
    user = User.query.get(session['user_id'])
    current_role = SessionManager.get_current_role()
    
    if current_role != 'prestador':
        flash('Você precisa estar no papel de Prestador para excluir ordens', 'warning')
        return redirect(url_for('cliente'))
    
    ordem_id = request.form.get('ordem_id')
    ordem = OrdemServico.query.get_or_404(ordem_id)
    
    # Check if order belongs to current user
    if ordem.prestador_id != session['user_id']:
        flash('Acesso negado', 'error')
        return redirect(url_for('prestador'))
    
    # Only allow cancelling orders that are not finished
    if ordem.status in ['finalizado', 'cancelado']:
        flash('Ordens finalizadas ou já canceladas não podem ser canceladas', 'error')
        return redirect(url_for('prestador'))
    
    try:
        prestador = User.query.get(session['user_id'])
        
        # Calculate guarantee tokens and penalty using new configuration
        taxa_bloqueio_config = Configuracao.query.filter_by(chave='taxa_bloqueio_garantia').first()
        
        if taxa_bloqueio_config and taxa_bloqueio_config.valor:
            # Use specific guarantee blocking rate
            taxa_bloqueio = float(taxa_bloqueio_config.valor) / 100
            tokens_garantia_bloqueados = float(ordem.valor) * taxa_bloqueio
        else:
            # Fallback to old calculation method
            taxa_desistencia_config = Configuracao.query.filter_by(chave='taxa_penalidade_desistencia').first()
            taxa_servico_config = Configuracao.query.filter_by(chave='taxa_transacao').first()
            
            taxa_desistencia = float(taxa_desistencia_config.valor) / 100 if taxa_desistencia_config else 0.10
            taxa_servico = float(taxa_servico_config.valor) / 100 if taxa_servico_config else 0.035
            
            valor_taxa_desistencia = float(ordem.valor) * taxa_desistencia
            valor_taxa_servico = float(ordem.valor) * taxa_servico
            tokens_garantia_bloqueados = max(valor_taxa_desistencia, valor_taxa_servico)
        
        # Always calculate penalty fee for comparison
        taxa_desistencia_config = Configuracao.query.filter_by(chave='taxa_penalidade_desistencia').first()
        taxa_desistencia = float(taxa_desistencia_config.valor) / 100 if taxa_desistencia_config else 0.10
        valor_taxa_desistencia = float(ordem.valor) * taxa_desistencia
        
        # Import WalletService
        from services.wallet_service import WalletService
        wallet = WalletService.get_user_wallet(prestador.id)
        
        # Check if client has accepted the order
        if ordem.status == 'pendente':
            # Order not accepted by client - release guarantee tokens without penalty
            if wallet.balance_locked >= tokens_garantia_bloqueados:
                wallet.unlock_balance(tokens_garantia_bloqueados)
                logging.info(f'Released {tokens_garantia_bloqueados:.2f} blocked tokens for provider {prestador.id} after cancelling order {ordem.id}')
            
            flash_message = 'Ordem de serviço cancelada! Tokens de garantia liberados (sem penalidade).'
        else:
            # Order was accepted - need to handle both provider and client tokens
            
            # Release client's blocked tokens if order was accepted
            if ordem.cliente_id:
                cliente_wallet = WalletService.get_user_wallet(ordem.cliente_id)
                valor_servico = float(ordem.valor)
                taxa_contestacao = valor_servico * 0.15  # 15% contestation fee
                total_cliente_bloqueado = valor_servico + taxa_contestacao
                
                # Release client's blocked tokens
                if cliente_wallet.balance_locked >= total_cliente_bloqueado:
                    cliente_wallet.unlock_balance(total_cliente_bloqueado)
                    logging.info(f'Released {total_cliente_bloqueado:.2f} blocked tokens for client {ordem.cliente_id} after provider cancelled order {ordem.id}')
            
            # Handle provider's tokens and penalty
            if wallet.balance_locked >= tokens_garantia_bloqueados:
                # First unlock the provider's tokens
                wallet.unlock_balance(tokens_garantia_bloqueados)
                
                # Then deduct the penalty from available balance
                if wallet.balance_available >= valor_taxa_desistencia:
                    wallet.balance_available -= valor_taxa_desistencia
                    
                    # Transfer penalty to admin wallet
                    admin_wallet = WalletService.get_admin_wallet()
                    admin_wallet.balance_available += valor_taxa_desistencia
                    
                    # Log the penalty transaction
                    logging.info(f'Taxa de desistência aplicada: {valor_taxa_desistencia} tokens - OS #{ordem.id}')
                    
                    flash_message = f'Ordem cancelada! Taxa de desistência de R$ {valor_taxa_desistencia:.2f} cobrada. Tokens do cliente liberados.'
                else:
                    flash('Erro: Saldo insuficiente para taxa de desistência após liberação da garantia.', 'error')
                    return redirect(url_for('prestador'))
            else:
                flash('Erro: Garantia insuficiente. Entre em contato com o suporte.', 'error')
                return redirect(url_for('prestador'))
        
        # Update order status instead of deleting
        ordem.status = 'cancelado'
        db.session.commit()
        
        flash(flash_message, 'success')
        
    except Exception as e:
        db.session.rollback()
        flash('Erro ao cancelar ordem de serviço', 'error')
        logging.error(f"Error cancelling order: {e}")
    
    return redirect(url_for('prestador'))

@app.route('/os/<link_id>')
def visualizar_os(link_id):
    ordem = OrdemServico.query.filter_by(link_id=link_id).first()
    if not ordem:
        flash('Ordem de Serviço não encontrada', 'error')
        return redirect(url_for('index'))
    
    # VERIFICAR SE A ORDEM JÁ FOI PROCESSADA
    if ordem.status != 'pendente':
        if 'user_id' in session:
            # Se usuário está logado, redireciona para dashboard
            user = User.query.get(session['user_id'])
            if user:
                if ordem.status == 'aceito':
                    flash('Esta ordem já foi aceita. Você pode acompanhá-la no seu painel.', 'info')
                elif ordem.status == 'rejeitado':
                    flash('Esta ordem foi rejeitada.', 'info')
                elif ordem.status == 'cancelado':
                    flash('Esta ordem foi cancelada.', 'info')
                else:
                    flash('Esta ordem já foi processada.', 'info')
                
                # Redireciona para o dashboard apropriado
                if user.role == 'cliente':
                    return redirect(url_for('cliente'))
                elif user.role == 'prestador':
                    return redirect(url_for('prestador'))
                else:
                    return redirect(url_for('index'))
        else:
            # Se não está logado, mostra mensagem e vai para página inicial
            if ordem.status == 'aceito':
                flash('Esta ordem já foi aceita e está em andamento.', 'info')
            elif ordem.status == 'rejeitado':
                flash('Esta ordem foi rejeitada.', 'info')
            elif ordem.status == 'cancelado':
                flash('Esta ordem foi cancelada.', 'info')
            else:
                flash('Esta ordem já foi processada.', 'info')
            return redirect(url_for('index'))
    
    # Get prestador info
    prestador = User.query.get(ordem.prestador_id)
    
    # Get platform configurations
    taxa_transacao_config = Configuracao.query.filter_by(chave='taxa_transacao').first()
    taxa_penalidade_config = Configuracao.query.filter_by(chave='taxa_penalidade_desistencia').first()
    
    taxa_transacao = float(taxa_transacao_config.valor) if taxa_transacao_config else 3.5
    taxa_penalidade = float(taxa_penalidade_config.valor) if taxa_penalidade_config else 10.0
    
    return render_template('visualizar_os.html', 
                         ordem=ordem, 
                         prestador=prestador,
                         taxa_transacao=taxa_transacao,
                         taxa_penalidade=taxa_penalidade)

@app.route('/aceitar_os', methods=['POST'])
def aceitar_os():
    link_id = request.form.get('link_id')
    
    logging.info(f"=== ACEITAR_OS: Iniciando processo de aceitação para link_id: {link_id}")
    
    ordem = OrdemServico.query.filter_by(link_id=link_id).first()
    if not ordem:
        logging.error(f"ACEITAR_OS: Ordem não encontrada para link_id: {link_id}")
        flash('Ordem de Serviço não encontrada', 'error')
        return redirect(url_for('index'))
    
    logging.info(f"ACEITAR_OS: Ordem #{ordem.id} encontrada - Status: {ordem.status}, Cliente ID: {ordem.cliente_id}")
    
    # Verificar se a ordem já foi processada
    if ordem.status != 'pendente':
        logging.warning(f"ACEITAR_OS: Ordem #{ordem.id} já processada com status: {ordem.status}")
        flash(f'Esta ordem já foi {ordem.status}. Não é possível aceitar novamente.', 'warning')
        return redirect(url_for('index'))
    
    # Store order info in session and redirect to registration
    session['accepting_order_id'] = ordem.id
    session['accepting_order_link'] = link_id
    session['redirect_after_login'] = url_for('complete_order_acceptance')
    
    logging.info(f"ACEITAR_OS: Sessão configurada - order_id: {ordem.id}, redirecionando para registro")
    
    # Redirect to registration page
    return redirect(url_for('register'))

@app.route('/complete_order_acceptance')
@require_login
def complete_order_acceptance():
    """Complete order acceptance after user registration/login"""
    
    # Get order info from session
    order_id = session.get('accepting_order_id')
    link_id = session.get('accepting_order_link')
    
    if not order_id:
        flash('Nenhuma ordem para processar', 'error')
        return redirect(url_for('cliente'))
    
    try:
        # Usar TransactionProcessor para aceite completo com validações corretas
        resultado = TransactionProcessor.process_order_acceptance(session['user_id'], order_id)
        
        if not resultado.success:
            flash(resultado.message, 'error')
            return redirect(url_for('cliente'))
        
        # Clear session variables
        session.pop('accepting_order_id', None)
        session.pop('accepting_order_link', None)
        session.pop('redirect_after_login', None)
        
        flash(resultado.message, 'success')
        return redirect(url_for('cliente'))
        
    except Exception as e:
        db.session.rollback()
        logging.error(f"Error completing order acceptance: {e}")
        flash('Erro ao processar aceite da ordem', 'error')
        return redirect(url_for('cliente'))

@app.route('/order_acceptance_page')
@require_login
def order_acceptance_page():
    """Show order details and token purchase instructions after registration via invitation"""
    
    # Get order info from URL parameter or session
    link_id = request.args.get('link_id')
    order_id = session.get('accepting_order_id')
    user_id = session.get('user_id')
    
    logging.info(f"=== ORDER_ACCEPTANCE_PAGE: user_id: {user_id}, order_id: {order_id}, link_id: {link_id}")
    
    if link_id:
        # Find order by link_id and set it in session
        ordem = OrdemServico.query.filter_by(link_id=link_id).first()
        if ordem:
            session['accepting_order_id'] = ordem.id
            order_id = ordem.id
            logging.info(f"ORDER_ACCEPTANCE_PAGE: Encontrada ordem #{ordem.id} por link_id")
    elif order_id:
        ordem = OrdemServico.query.get(order_id)
        logging.info(f"ORDER_ACCEPTANCE_PAGE: Carregando ordem #{order_id} da sessão")
    else:
        logging.warning("ORDER_ACCEPTANCE_PAGE: Nenhuma ordem para processar")
        flash('Nenhuma ordem para processar', 'error')
        return redirect(url_for('cliente'))
    
    if not ordem:
        ordem = OrdemServico.query.get(order_id)
    if not ordem:
        flash('Ordem de Serviço não encontrada', 'error')
        return redirect(url_for('cliente'))
    
    # VERIFICAR SE A ORDEM JÁ FOI ACEITA OU PROCESSADA
    if ordem.status != 'pendente':
        # Limpar variáveis de sessão
        session.pop('accepting_order_id', None)
        session.pop('accepting_order_link', None)
        session.pop('redirect_after_login', None)
        
        if ordem.status == 'aceito':
            flash('Esta ordem já foi aceita. Você pode acompanhá-la no seu painel.', 'info')
        elif ordem.status == 'rejeitado':
            flash('Esta ordem foi rejeitada.', 'info')
        elif ordem.status == 'cancelado':
            flash('Esta ordem foi cancelada.', 'info')
        else:
            flash('Esta ordem já foi processada.', 'info')
        
        return redirect(url_for('cliente'))
    
    prestador = User.query.get(ordem.prestador_id)
    cliente = User.query.get(session['user_id'])
    
    # Obter taxa de contestação atual da configuração
    from services.tax_calculator import TaxCalculator
    rates = TaxCalculator.get_current_rates()
    
    # Calcular total necessário usando TaxCalculator
    client_needed = TaxCalculator.calculate_client_total_needed(float(ordem.valor))
    
    return render_template('order_acceptance.html', 
                         ordem=ordem, 
                         prestador=prestador,
                         cliente=cliente,
                         taxa_contestacao_rate=rates.contestation_rate,
                         client_calculation=client_needed)

@app.route('/process_order_acceptance', methods=['POST'])
@require_login
def process_order_acceptance():
    """Process order acceptance with token purchase and blocking"""
    
    order_id = session.get('accepting_order_id')
    user_id = session.get('user_id')
    
    logging.info(f"=== PROCESS_ORDER_ACCEPTANCE: user_id: {user_id}, order_id: {order_id}")
    
    if not order_id:
        logging.error("PROCESS_ORDER_ACCEPTANCE: Nenhuma ordem na sessão")
        flash('Nenhuma ordem para processar', 'error')
        return redirect(url_for('cliente'))
    
    try:
        logging.info(f"PROCESS_ORDER_ACCEPTANCE: Processando aceitação da ordem #{order_id} pelo usuário #{user_id}")
        
        # CORREÇÃO: Usar TransactionProcessor para validação correta
        resultado = TransactionProcessor.process_order_acceptance(user_id, order_id)
        
        if not resultado.success:
            logging.error(f"PROCESS_ORDER_ACCEPTANCE: Falha - {resultado.message}")
            flash(resultado.message, 'error')
            return redirect(url_for('order_acceptance_page'))
        
        logging.info(f"PROCESS_ORDER_ACCEPTANCE: Sucesso - {resultado.message}")
        
        # Clear session variables
        session.pop('accepting_order_id', None)
        session.pop('accepting_order_link', None)
        session.pop('redirect_after_login', None)
        
        flash(resultado.message, 'success')
        return redirect(url_for('cliente'))
        
    except Exception as e:
        flash(f'Erro ao processar ordem: {str(e)}', 'error')
        return redirect(url_for('order_acceptance_page'))

@app.route('/recusar_os', methods=['POST'])
def recusar_os():
    from services.wallet_service import WalletService
    
    link_id = request.form.get('link_id')
    
    try:
        ordem = OrdemServico.query.filter_by(link_id=link_id).first()
        if not ordem:
            flash('Ordem de Serviço não encontrada', 'error')
            return redirect(url_for('index'))
        
        # Update order status
        ordem.status = 'rejeitado'
        
        # Release provider's blocked tokens if any
        if ordem.prestador_id:
            prestador = User.query.get(ordem.prestador_id)
            if prestador:
                # Calculate the amount that was blocked
                valor_servico = float(ordem.valor)
                taxa_bloqueio_config = Configuracao.query.filter_by(chave='taxa_bloqueio_garantia').first()
                if taxa_bloqueio_config:
                    taxa_bloqueio = float(taxa_bloqueio_config.valor) / 100
                    tokens_bloqueados = valor_servico * taxa_bloqueio
                    
                    # Release the blocked tokens
                    wallet = WalletService.get_user_wallet(prestador.id)
                    if wallet.balance_locked >= tokens_bloqueados:
                        wallet.unlock_balance(tokens_bloqueados)
                        logging.info(f'Released {tokens_bloqueados:.2f} blocked tokens for provider {prestador.id} after order {ordem.id} rejection')
        
        # Create transaction record
        # Rejeição registrada no histórico da ordem
        logging.info(f'Ordem {ordem.id} rejeitada pelo cliente')
        db.session.commit()
        
        # Clear session variables if this was a pending acceptance
        session.pop('accepting_order_id', None)
        session.pop('accepting_order_link', None)
        
        flash('Ordem recusada com sucesso', 'info')
        
        # Redirect to login if user is not logged in, otherwise to client dashboard
        if 'user_id' in session:
            return redirect(url_for('cliente'))
        else:
            return redirect(url_for('index'))
            
    except Exception as e:
        db.session.rollback()
        flash('Erro ao recusar ordem', 'error')
        logging.error(f"Error rejecting order: {e}")
        return redirect(url_for('index'))

@app.route('/finalizar_servico', methods=['POST'])
@require_prestador
def finalizar_servico():
    
    ordem_id = request.form.get('ordem_id')
    
    try:
        ordem = OrdemServico.query.get(ordem_id)
        if ordem:
            # NOVA REGRA: Prestador informa conclusão, mas tokens só liberados após confirmação do cliente
            ordem.status = 'aguardando_confirmacao_cliente'
            
            # Registra apenas que o prestador declarou o serviço como concluído
            # Finalização pelo prestador registrada no histórico
            logging.info(f'Prestador finalizou ordem {ordem.id} - aguardando confirmação do cliente')
            
            # Enviar notificação para o cliente confirmar/avaliar
            try:
                cliente = User.query.get(ordem.cliente_id)
                if cliente and cliente.phone:
                    # TODO: Implementar notificação quando WhatsApp estiver configurado
                    # messaging_service.send_service_completion_notification(cliente.phone, ordem)
                    logging.info(f'Cliente {cliente.id} deve ser notificado sobre conclusão da ordem {ordem.id}')
            except Exception as e:
                logging.error(f'Erro ao processar notificação: {e}')
                # Não falhar a operação se a notificação falhar
            
            db.session.commit()
            flash('Serviço marcado como concluído! O cliente receberá uma notificação para confirmar e avaliar o serviço. Seus tokens serão liberados após a confirmação.', 'info')
    except Exception as e:
        db.session.rollback()
        flash('Erro ao finalizar serviço', 'error')
        logging.error(f"Error finalizing service: {e}")
    
    return redirect(url_for('dashboard'))

@app.route('/cancelar_ordem', methods=['POST'])
@require_login
def cancelar_ordem():
    """
    Cancela uma ordem de serviço
    Tanto prestador quanto cliente podem cancelar
    """
    ordem_id = request.form.get('ordem_id')
    user_id = session.get('user_id')
    
    if not ordem_id:
        flash('Ordem não especificada', 'error')
        return redirect(url_for('dashboard'))
    
    try:
        ordem = OrdemServico.query.get(ordem_id)
        if not ordem:
            flash('Ordem não encontrada', 'error')
            return redirect(url_for('dashboard'))
        
        # Verificar se o usuário pode cancelar esta ordem
        is_prestador = ordem.prestador_id == user_id
        is_cliente = ordem.cliente_id == user_id
        
        if not is_prestador and not is_cliente:
            flash('Você não tem permissão para cancelar esta ordem', 'error')
            return redirect(url_for('dashboard'))
        
        # Verificar se a ordem pode ser cancelada
        if ordem.status not in ['pendente', 'aceito', 'garantido']:
            if ordem.status == 'aguardando_confirmacao_cliente':
                flash('Esta ordem não pode ser cancelada pois o serviço já foi finalizado. Use a opção de contestar se houver problemas.', 'error')
            else:
                flash('Esta ordem não pode mais ser cancelada', 'error')
            return redirect(url_for('dashboard'))
        
        # Processar cancelamento baseado em quem está cancelando
        if is_prestador:
            resultado = TransactionProcessor.process_order_cancellation(
                int(ordem_id), 
                'prestador'
            )
        else:
            resultado = TransactionProcessor.process_order_cancellation(
                int(ordem_id),
                'cliente'
            )
        
        if resultado.success:
            flash(resultado.message, 'success')
        else:
            flash(resultado.message, 'error')
            
    except Exception as e:
        db.session.rollback()
        logging.error(f"Erro ao cancelar ordem: {e}")
        flash('Erro ao processar cancelamento', 'error')
    
    return redirect(url_for('dashboard'))

@app.route('/confirmar_servico', methods=['POST'])
@require_cliente
def confirmar_servico():
    """Cliente confirma e avalia o serviço - libera tokens para prestador"""
    
    # Verificar se o usuário pode atuar como cliente
    user = User.query.get(session['user_id'])
    if not user or not user.can_be_cliente():
        flash('Acesso negado', 'error')
        return redirect(url_for('index'))
    
    ordem_id = request.form.get('ordem_id')
    nota_cliente = request.form.get('nota_cliente')
    comentario_avaliacao = request.form.get('comentario_avaliacao', '')
    
    try:
        # Validar nota
        if not nota_cliente or nota_cliente.strip() == '':
            flash('Nota é obrigatória para confirmar o serviço', 'error')
            return redirect(url_for('cliente'))
        
        try:
            nota = int(nota_cliente)
            if nota < 1 or nota > 5:
                flash('Nota deve ser entre 1 e 5', 'error')
                return redirect(url_for('cliente'))
        except (ValueError, TypeError):
            flash('Nota inválida', 'error')
            return redirect(url_for('cliente'))
        
        # Usar TransactionProcessor para processar a confirmação corretamente
        resultado = TransactionProcessor.process_service_completion(
            int(ordem_id),
            nota,
            comentario_avaliacao
        )
        
        if resultado.success:
            # Success message with evaluation
            estrelas = '⭐' * nota
            flash(f'Serviço confirmado com sucesso! Avaliação: {estrelas} ({nota}/5). {resultado.message}', 'success')
        else:
            flash(resultado.message, 'error')
        
    except Exception as e:
        db.session.rollback()
        flash('Erro ao confirmar serviço', 'error')
        logging.error(f"Error confirming service: {e}")
    
    return redirect(url_for('cliente'))

@app.route('/contestar_servico', methods=['POST'])
@require_cliente
def contestar_servico():
    """Cliente contesta o serviço - entra em mediação administrativa"""
    
    # Allow both cliente and dual user types to contest services
    user = User.query.get(session['user_id'])
    current_role = SessionManager.get_current_role()
    if current_role != 'cliente' and not user.can_be_cliente():
        flash('Apenas clientes podem contestar serviços', 'error')
        return redirect(url_for('cliente'))
    
    ordem_id = request.form.get('ordem_id')
    motivo_contestacao = request.form.get('motivo_contestacao', '')
    descricao_contestacao = request.form.get('descricao_contestacao', '')
    
    # Combine reason and description
    motivo_completo = f"{motivo_contestacao}: {descricao_contestacao}" if descricao_contestacao else motivo_contestacao
    
    try:
        ordem = OrdemServico.query.get(ordem_id)
        if not ordem or ordem.cliente_id != session['user_id']:
            flash('Ordem de Serviço não encontrada ou sem permissão', 'error')
            return redirect(url_for('cliente'))
        
        if ordem.status != 'aguardando_confirmacao_cliente':
            flash('Esta ordem não está aguardando confirmação', 'error')
            return redirect(url_for('cliente'))
        
        if not motivo_contestacao.strip():
            flash('Motivo da contestação é obrigatório', 'error')
            return redirect(url_for('cliente'))
        
        # Atualizar ordem para contestação
        ordem.status = 'contestado'
        ordem.motivo_contestacao = motivo_completo
        ordem.data_contestacao = datetime.now()
        
        # Registrar contestação como transação
        # Contestação registrada no histórico da ordem
        logging.info(f'Serviço contestado - Ordem {ordem.id}: {motivo_contestacao[:100]}')
        
        # Notificar administradores sobre nova disputa
        try:
            admins = AdminUser.query.filter_by(active=True).all()
            for admin in admins:
                # Aqui poderia enviar email ou notificação push
                logging.info(f'Nova disputa na ordem {ordem.id} - Admin {admin.email} deve ser notificado')
        except Exception as e:
            logging.error(f'Erro ao notificar admins: {e}')
        
        db.session.commit()
        
        flash('Contestação registrada com sucesso! Um administrador analisará o caso e entrará em contato.', 'info')
        
    except Exception as e:
        db.session.rollback()
        flash('Erro ao contestar serviço', 'error')
        logging.error(f"Error contesting service: {e}")
    
    return redirect(url_for('cliente'))

# Admin routes
@app.route('/admin')
@admin_required
def admin_dashboard():
    
    # Get dashboard statistics
    total_users = User.query.count()
    total_orders = OrdemServico.query.count()
    # Ordens que já têm escrow (cliente aceitou e pagou) 
    active_orders = OrdemServico.query.filter(OrdemServico.status.in_(['aceito', 'garantido', 'contestado', 'em_mediacao'])).count()
    # Ordens aguardando cliente aceitar
    pending_orders = OrdemServico.query.filter(OrdemServico.status.in_(['pendente', 'aguardando_confirmacao_cliente'])).count()
    
    # Estatísticas de contestações
    contestacoes_pendentes = OrdemServico.query.filter(
        OrdemServico.status.in_(['contestado', 'em_mediacao'])
    ).count()
    
    # Estatísticas de tokens (usando Wallet Digital)
    from wallet_models import WalletTransaction
    total_transacoes = WalletTransaction.query.count()
    # Calcular tokens em circulação usando Wallet Digital
    from wallet_models import Wallet
    tokens_circulacao = db.session.query(
        db.func.sum(Wallet.balance_available + Wallet.balance_locked)
    ).scalar() or 0
    tokens_bloqueados = db.session.query(db.func.sum(OrdemServico.valor)).filter(
        OrdemServico.status.in_(['garantido', 'contestado', 'em_mediacao'])
    ).scalar() or 0
    
    # Contestações recentes para o dashboard
    contestacoes_recentes = OrdemServico.query.filter(
        OrdemServico.status.in_(['contestado', 'em_mediacao'])
    ).order_by(OrdemServico.data_contestacao.desc()).limit(5).all()
    
    # Lista de usuários para modal de criação de tokens
    usuarios = User.query.order_by(User.nome).all()
    
    # Calcular receitas de taxas diretamente das ordens finalizadas
    receitas_taxas = db.session.query(db.func.sum(OrdemServico.taxa_paga)).filter(
        OrdemServico.status == 'finalizado',
        OrdemServico.taxa_paga.isnot(None)
    ).scalar() or 0
    
    # Calcular penalidades de cancelamentos das wallet_transactions
    from wallet_models import WalletTransaction
    receitas_penalidades = db.session.query(db.func.sum(WalletTransaction.amount)).filter(
        WalletTransaction.description.like('%Penalidade por cancelamento%'),
        WalletTransaction.to_wallet_id == 1,  # ADMIN-MASTER-WALLET
        WalletTransaction.transaction_type == 'transfer_from_guarantee'
    ).scalar() or 0
    
    # Total de receitas da plataforma
    receitas_totais = float(receitas_taxas) + float(receitas_penalidades)
    
    # ADICIONADO: Estatísticas de Escrow para dashboard principal
    # RF007: imports já disponíveis do início do arquivo
    active_escrows = EscrowWallet.query.filter_by(status=EscrowStatus.ATIVA).all()
    total_escrows = len(active_escrows)
    
    # Calcular total em escrows usando saldos reais das carteiras
    total_in_escrow = 0
    for escrow in active_escrows:
        escrow_wallet = Wallet.query.filter_by(wallet_address=escrow.wallet_address).first()
        if escrow_wallet:
            total_in_escrow += escrow_wallet.balance_available + escrow_wallet.balance_locked
    
    # ADICIONADO: Listas detalhadas para dashboard
    # Ordens ativas recentes (top 5)
    ordens_ativas_lista = OrdemServico.query.filter(
        OrdemServico.status.in_(['aceito', 'garantido', 'contestado', 'em_mediacao'])
    ).order_by(OrdemServico.created_at.desc()).limit(5).all()
    
    # Escrows ativos detalhados (top 5) com valores
    escrows_detalhados = []
    for escrow in active_escrows[:5]:
        escrow_wallet = Wallet.query.filter_by(wallet_address=escrow.wallet_address).first()
        valor_escrow = 0
        if escrow_wallet:
            valor_escrow = escrow_wallet.balance_available + escrow_wallet.balance_locked
        
        escrows_detalhados.append({
            'escrow': escrow,
            'valor': valor_escrow
        })
    
    # Get admin's token balance from ADMIN-MASTER-WALLET
    admin_id = session['admin_id']
    admin = AdminUser.query.get(admin_id)
    admin_token_balance = 0
    if admin:
        # Buscar saldo direto da wallet administrativa
        admin_wallet = Wallet.query.filter_by(wallet_address='ADMIN-MASTER-WALLET').first()
        if admin_wallet:
            admin_token_balance = float(admin_wallet.balance_available)
        else:
            # Criar wallet admin se não existir
            admin_wallet = Wallet(
                wallet_address='ADMIN-MASTER-WALLET',
                wallet_type='ADMIN',
                owner_id=0,
                balance_available=1000000.00,
                balance_locked=0,
                is_active=True
            )
            db.session.add(admin_wallet)
            db.session.commit()
            admin_token_balance = 1000000.00
            logging.info("Created ADMIN-MASTER-WALLET with initial balance")
    
    stats = {
        'total_users': total_users,
        'total_orders': total_orders,
        'active_orders': active_orders,
        'pending_orders': pending_orders,
        'contestacoes_pendentes': contestacoes_pendentes,
        'tokens_circulacao': tokens_circulacao,
        'tokens_bloqueados': tokens_bloqueados,
        'admin_token_balance': admin_token_balance,
        'receitas_taxas': receitas_taxas,
        'receitas_penalidades': receitas_penalidades,
        'receitas_totais': receitas_totais,
        'total_escrows': total_escrows,
        'total_in_escrow': total_in_escrow
    }
    
    return render_template('admin_dashboard.html', 
                         stats=stats, 
                         contestacoes_recentes=contestacoes_recentes,
                         usuarios=usuarios,
                         ordens_ativas_lista=ordens_ativas_lista,
                         escrows_detalhados=escrows_detalhados)

@app.route('/admin/users')
@admin_required
def admin_users():
    
    users = User.query.order_by(User.created_at.desc()).all()
    admin_users = AdminUser.query.order_by(AdminUser.created_at.desc()).all()
    
    return render_template('admin_users.html', users=users, admin_users=admin_users)

# FUNÇÕES OBSOLETAS REMOVIDAS: admin_transacao_detalhes e admin_transacoes 
# Essas funções foram removidas pois utilizavam a tabela TransacaoToken obsoleta
# O sistema agora usa apenas TransacaoToken para gerenciamento de tokens

@app.route('/admin/auditoria')
@admin_required
def admin_auditoria():
    """Página de auditoria completa de tokens com PDR v3"""
    
    try:
        # Importar WalletService no início
        from services.wallet_service import WalletService
        
        # Usar sistema PDR v3 de auditoria
        relatorio_pdr = WalletService.audit_system_balances()
        
        # Análise geral do sistema usando Wallet Digital
        # Total criado agora vem do sistema de Wallet
        from wallet_models import WalletTransaction
        total_criado = db.session.query(
            db.func.sum(WalletTransaction.amount)
        ).filter(
            WalletTransaction.transaction_type == 'mint',
            WalletTransaction.from_wallet_id.is_(None)
        ).scalar() or 0
        
        # Total em carteiras usando Wallet Digital
        from wallet_models import Wallet
        total_carteiras = db.session.query(
            db.func.sum(Wallet.balance_available + Wallet.balance_locked)
        ).scalar() or 0
        
        diferenca_sistema = float(total_criado - total_carteiras)
        
        # 2. Análise por usuário
        usuarios_analise = []
        # Usuários com tokens usando Wallet Digital  
        from wallet_models import Wallet
        usuarios_com_tokens = db.session.query(User).join(Wallet, User.wallet_address == Wallet.wallet_address).filter(
            (Wallet.balance_available > 0) | (Wallet.balance_locked > 0)
        ).all()
        
        for user in usuarios_com_tokens:
            # Usar wallet transactions em vez de tabela antiga
            wallet = WalletService.get_user_wallet(user.id)
            creditos = 0
            debitos = 0
            
            if wallet:
                # Somar créditos (recebimentos)
                creditos = db.session.query(
                    db.func.sum(WalletTransaction.amount)
                ).filter(
                    WalletTransaction.to_wallet_id == wallet.id
                ).scalar() or 0
                
                # Somar débitos (envios)
                debitos = db.session.query(
                    db.func.sum(WalletTransaction.amount)
                ).filter(
                    WalletTransaction.from_wallet_id == wallet.id
                ).scalar() or 0
            
            saldo_calculado = float(creditos - debitos)
            
            # Obter carteira do usuário usando Wallet Digital
            wallet = WalletService.get_user_wallet(user.id)
            if wallet:
                saldo_real = float(wallet.balance_available + wallet.balance_locked)
            else:
                saldo_real = 0.0
            
            diferenca = saldo_real - saldo_calculado
            
            usuarios_analise.append({
                'user': user,
                'creditos': float(creditos),
                'debitos': float(debitos),
                'saldo_calculado': saldo_calculado,
                'saldo_real': saldo_real,
                'diferenca': diferenca,
                'status': 'OK' if abs(diferenca) < 0.01 else 'INCONSISTÊNCIA'
            })
        
        # 3. Análise de taxas do sistema usando Wallet
        taxas_recebidas = db.session.query(
            db.func.sum(WalletTransaction.amount)
        ).filter(
            WalletTransaction.description.like('%taxa%'),
            WalletTransaction.transaction_type == 'transfer'
        ).scalar() or 0
        
        taxas_pagas = 0  # Sistema novo não tem débitos de taxa separados
        
        # 4. Últimas transações com problemas potenciais
        transacoes_suspeitas = []  # Sistema novo tem rastreabilidade completa
        
        # 5. Rastreamento de tokens criados
        tokens_origem = db.session.query(
            WalletTransaction.transaction_hash.label('codigo_unico'),
            WalletTransaction.amount.label('quantidade'),
            WalletTransaction.description.label('descricao'),
            WalletTransaction.created_at,
            Wallet.wallet_address.label('usuario_nome')
        ).join(Wallet, WalletTransaction.to_wallet_id == Wallet.id).filter(
            WalletTransaction.transaction_type == 'mint'
        ).order_by(WalletTransaction.created_at.desc()).all()
        
        context = {
            'total_criado': float(total_criado),
            'total_carteiras': float(total_carteiras),
            'diferenca_sistema': diferenca_sistema,
            'usuarios_analise': usuarios_analise,
            'taxas_recebidas': float(taxas_recebidas),
            'taxas_pagas': float(taxas_pagas),
            'diferenca_taxas': float(taxas_pagas - taxas_recebidas),
            'transacoes_suspeitas': transacoes_suspeitas,
            'tokens_origem': tokens_origem,
            # PDR v3 - Relatório de auditoria avançada
            'relatorio_pdr': relatorio_pdr
        }
        
        return render_template('admin_auditoria.html', **context)
        
    except Exception as e:
        logging.error(f"Error in admin_auditoria: {e}")
        flash('Erro ao carregar auditoria', 'error')
        return redirect(url_for('admin_dashboard'))

@app.route('/admin/rebalanceamento', methods=['POST'])
@admin_required
def admin_rebalanceamento():
    """Rota para rebalanceamento controlado pelo administrador"""
    
    try:
        # Só executa se o admin aprovar explicitamente
        aprovacao = request.form.get('aprovar_rebalanceamento') == 'true'
        
        if not aprovacao:
            flash('Rebalanceamento cancelado. É necessária aprovação explícita.', 'warning')
            return redirect(url_for('admin_auditoria'))
        
        # Executar rebalanceamento com aprovação
        sucesso, mensagem = WalletService.fix_balance_inconsistencies(admin_approved=True)
        
        if sucesso:
            flash(f'✅ {mensagem}', 'success')
            logging.info(f"Admin {session.get('admin_id')} executou rebalanceamento do sistema")
        else:
            flash(f'❌ {mensagem}', 'error')
            
    except Exception as e:
        logging.error(f"Erro no rebalanceamento administrativo: {e}")
        flash('Erro interno no rebalanceamento. Verifique os logs.', 'error')
    
    return redirect(url_for('admin_auditoria'))

@app.route('/admin/logs_rebalanceamento')
@admin_required  
def admin_logs_rebalanceamento():
    """Página para consultar logs de rebalanceamentos executados"""
    
    try:
        # Buscar todas as transações de rebalanceamento
        # Logs de rebalanceamento agora usam WalletTransaction
        from wallet_models import WalletTransaction
        logs_rebalanceamento = WalletTransaction.query.filter(
            WalletTransaction.description.like('%REBALANCEAMENTO AUTORIZADO%')
        ).order_by(WalletTransaction.created_at.desc()).all()
        
        # Agrupar por data para melhor visualização
        logs_agrupados = {}
        for log in logs_rebalanceamento:
            data_key = log.created_at.strftime('%d/%m/%Y')
            if data_key not in logs_agrupados:
                logs_agrupados[data_key] = []
            logs_agrupados[data_key].append(log)
        
        # Estatísticas gerais
        total_rebalanceamentos = len(logs_rebalanceamento)
        valor_total_corrigido = sum(log.quantidade for log in logs_rebalanceamento)
        usuarios_afetados = len(set(log.user_id for log in logs_rebalanceamento))
        
        context = {
            'logs_rebalanceamento': logs_rebalanceamento[:50],  # Últimos 50
            'logs_agrupados': dict(sorted(logs_agrupados.items(), reverse=True)),
            'total_rebalanceamentos': total_rebalanceamentos,
            'valor_total_corrigido': float(valor_total_corrigido),
            'usuarios_afetados': usuarios_afetados,
            'tem_logs': len(logs_rebalanceamento) > 0
        }
        
        return render_template('admin_logs_rebalanceamento.html', **context)
        
    except Exception as e:
        logging.error(f"Erro ao carregar logs de rebalanceamento: {e}")
        flash('Erro ao carregar logs de rebalanceamento', 'error')
        return redirect(url_for('admin_dashboard'))

@app.route('/admin/settings', methods=['GET', 'POST'])
@admin_required
def admin_settings():
    
    if request.method == 'POST':
        # Update configurations
        config_keys = [
            'taxa_transacao', 'taxa_penalidade_desistencia', 
            'taxa_contestacao', 'taxa_bloqueio_garantia', 'carteira_plataforma', 'mensagem_cliente'
        ]
        
        try:
            for key in config_keys:
                value = request.form.get(key)
                if value is not None:
                    config = Configuracao.query.filter_by(chave=key).first()
                    if config:
                        config.valor = value
                    else:
                        config = Configuracao(chave=key, valor=value)
                        db.session.add(config)
            
            db.session.commit()
            
            # Invalidar cache das taxas para que as novas configurações sejam aplicadas
            from services.tax_calculator import TaxCalculator
            TaxCalculator.clear_cache()
            
            flash('Configurações atualizadas com sucesso! Todas as mensagens do sistema foram atualizadas automaticamente.', 'success')
        except Exception as e:
            db.session.rollback()
            flash('Erro ao atualizar configurações', 'error')
            logging.error(f"Error updating configs: {e}")
    
    # Get current configurations
    configs = {}
    config_keys = [
        'taxa_transacao', 'taxa_penalidade_desistencia', 
        'taxa_contestacao', 'taxa_bloqueio_garantia', 'carteira_plataforma', 'mensagem_cliente'
    ]
    
    for key in config_keys:
        config = Configuracao.query.filter_by(chave=key).first()
        configs[key] = config.valor if config else ''
    
    return render_template('admin_settings.html', configs=configs)

@app.route('/admin/configuracoes', methods=['GET', 'POST'])
@admin_required
def admin_configuracoes():
    
    if request.method == 'POST':
        config_type = request.form.get('config_type')
        
        try:
            if config_type == 'whatsapp':
                # WhatsApp configuration
                Configuracao.set_config('whatsapp_phone_id', request.form.get('whatsapp_phone_id', ''), 'WhatsApp Phone Number ID')
                Configuracao.set_config('whatsapp_access_token', request.form.get('whatsapp_access_token', ''), 'WhatsApp Access Token')
                Configuracao.set_config('whatsapp_webhook_token', request.form.get('whatsapp_webhook_token', ''), 'WhatsApp Webhook Verify Token')
                Configuracao.set_config('whatsapp_business_id', request.form.get('whatsapp_business_id', ''), 'WhatsApp Business Account ID')
                flash('Configurações do WhatsApp salvas com sucesso!', 'success')
                
            elif config_type == 'telegram':
                # Telegram configuration
                Configuracao.set_config('telegram_bot_token', request.form.get('telegram_bot_token', ''), 'Telegram Bot Token')
                Configuracao.set_config('telegram_webhook_url', request.form.get('telegram_webhook_url', ''), 'Telegram Webhook URL')
                Configuracao.set_config('telegram_bot_username', request.form.get('telegram_bot_username', ''), 'Telegram Bot Username')
                flash('Configurações do Telegram salvas com sucesso!', 'success')
                
            elif config_type == 'blockchain':
                # Blockchain configuration
                Configuracao.set_config('blockchain_network', request.form.get('blockchain_network', ''), 'Rede Blockchain')
                Configuracao.set_config('blockchain_rpc_url', request.form.get('blockchain_rpc_url', ''), 'URL do RPC Blockchain')
                Configuracao.set_config('smart_contract_address', request.form.get('smart_contract_address', ''), 'Endereço do Smart Contract')
                Configuracao.set_config('wallet_private_key', request.form.get('wallet_private_key', ''), 'Chave Privada da Carteira')
                flash('Configurações de Blockchain salvas com sucesso!', 'success')
                
            elif config_type == 'payment':
                # Payment gateway configuration
                Configuracao.set_config('payment_provider', request.form.get('payment_provider', ''), 'Provedor de Pagamento')
                Configuracao.set_config('payment_public_key', request.form.get('payment_public_key', ''), 'Chave Pública do Gateway')
                Configuracao.set_config('payment_secret_key', request.form.get('payment_secret_key', ''), 'Chave Secreta do Gateway')
                Configuracao.set_config('payment_webhook_secret', request.form.get('payment_webhook_secret', ''), 'Webhook Secret')
                Configuracao.set_config('payment_mode', request.form.get('payment_mode', 'sandbox'), 'Modo de Operação')
                flash('Configurações de Pagamento salvas com sucesso!', 'success')
                
        except Exception as e:
            flash('Erro ao salvar configurações', 'error')
            logging.error(f"Error saving configurations: {e}")
    
    # Get all current configurations
    config_keys = [
        'whatsapp_phone_id', 'whatsapp_access_token', 'whatsapp_webhook_token', 'whatsapp_business_id',
        'telegram_bot_token', 'telegram_webhook_url', 'telegram_bot_username',
        'blockchain_network', 'blockchain_rpc_url', 'smart_contract_address', 'wallet_private_key',
        'payment_provider', 'payment_public_key', 'payment_secret_key', 'payment_webhook_secret', 'payment_mode'
    ]
    
    configs = {}
    for key in config_keys:
        configs[key] = Configuracao.get_config(key, '')
    
    return render_template('admin_configuracoes.html', configs=configs)

@app.route('/admin/test_integrations', methods=['POST'])
@admin_required
def admin_test_integrations():
    
    test_type = request.form.get('test_type')
    logging.info(f"Testing integration: {test_type}")
    results = {}
    
    try:
        if test_type == 'whatsapp':
            success, message = messaging_service.test_whatsapp_connection()
            results = {'whatsapp': {'success': success, 'message': message}}
            
        elif test_type == 'telegram':
            logging.info("Starting Telegram test...")
            success, message = messaging_service.test_telegram_connection()
            logging.info(f"Telegram test result: success={success}, message={message}")
            results = {'telegram': {'success': success, 'message': message}}
            
        elif test_type == 'blockchain':
            network_status = smart_contract_service.get_network_status()
            success = network_status['status'] == 'connected'
            message = f"Rede: {network_status['network']}, Status: {network_status['status']}"
            results = {'blockchain': {'success': success, 'message': message}}
            
        elif test_type == 'all':
            # Test all integrations
            whatsapp_success, whatsapp_msg = messaging_service.test_whatsapp_connection()
            telegram_success, telegram_msg = messaging_service.test_telegram_connection()
            blockchain_status = smart_contract_service.get_network_status()
            blockchain_success = blockchain_status['status'] == 'connected'
            blockchain_msg = f"Rede: {blockchain_status['network']}, Contratos: {blockchain_status['contracts_deployed']}"
            
            results = {
                'whatsapp': {'success': whatsapp_success, 'message': whatsapp_msg},
                'telegram': {'success': telegram_success, 'message': telegram_msg},
                'blockchain': {'success': blockchain_success, 'message': blockchain_msg}
            }
        else:
            logging.warning(f"Unknown test type: {test_type}")
            results = {'error': f'Tipo de teste desconhecido: {test_type}'}
    
    except Exception as e:
        logging.error(f"Error testing integrations: {e}")
        results = {'error': f'Erro interno: {str(e)}'}
    
    logging.info(f"Test results: {results}")
    return jsonify(results)

@app.route('/admin/create_user', methods=['POST'])
@admin_required
def admin_create_user():
    
    email = request.form.get('email')
    password = request.form.get('password')
    papel = request.form.get('papel')
    
    try:
        admin_user = AdminUser(
            email=email,
            papel=papel
        )
        admin_user.set_password(password)
        
        db.session.add(admin_user)
        db.session.commit()
        
        flash('Usuário administrativo criado com sucesso!', 'success')
    except Exception as e:
        db.session.rollback()
        flash('Erro ao criar usuário', 'error')
        logging.error(f"Error creating admin user: {e}")
    
    return redirect(url_for('admin_users'))

@app.route('/admin/edit_user', methods=['POST'])
@admin_required
def admin_edit_user():
    
    user_id = request.form.get('user_id')
    nome = request.form.get('nome')
    email = request.form.get('email') or None
    phone = request.form.get('phone')
    active = 'active' in request.form
    
    try:
        user = User.query.get(user_id)
        if user:
            user.nome = nome
            user.email = email
            user.phone = phone
            user.active = active
            
            db.session.commit()
            flash('Usuário atualizado com sucesso!', 'success')
        else:
            flash('Usuário não encontrado', 'error')
    except Exception as e:
        db.session.rollback()
        flash('Erro ao atualizar usuário', 'error')
        logging.error(f"Error updating user: {e}")
    
    return redirect(url_for('admin_users'))

@app.route('/admin/toggle_user', methods=['POST'])
@admin_required
def admin_toggle_user():
    
    user_id = request.form.get('user_id')
    
    try:
        user = User.query.get(user_id)
        if user:
            user.active = not user.active
            db.session.commit()
            
            status = 'ativado' if user.active else 'desativado'
            flash(f'Usuário {status} com sucesso!', 'success')
        else:
            flash('Usuário não encontrado', 'error')
    except Exception as e:
        db.session.rollback()
        flash('Erro ao alterar status do usuário', 'error')
        logging.error(f"Error toggling user: {e}")
    
    return redirect(url_for('admin_users'))

@app.route('/admin/toggle_admin_user', methods=['POST'])
@admin_required
def admin_toggle_admin_user():
    
    admin_id = request.form.get('admin_id')
    current_admin_id = session.get('admin_id')
    
    # Prevent self-deactivation
    if str(admin_id) == str(current_admin_id):
        flash('Você não pode desativar sua própria conta', 'error')
        return redirect(url_for('admin_users'))
    
    try:
        admin_user = AdminUser.query.get(admin_id)
        if admin_user:
            admin_user.active = not admin_user.active
            db.session.commit()
            
            status = 'ativado' if admin_user.active else 'desativado'
            flash(f'Administrador {status} com sucesso!', 'success')
        else:
            flash('Administrador não encontrado', 'error')
    except Exception as e:
        db.session.rollback()
        flash('Erro ao alterar status do administrador', 'error')
        logging.error(f"Error toggling admin: {e}")
    
    return redirect(url_for('admin_users'))

@app.route('/admin/reset_password', methods=['POST'])
@admin_required
def admin_reset_password():
    
    admin_id = request.form.get('admin_id')
    
    try:
        admin_user = AdminUser.query.get(admin_id)
        if admin_user:
            # Generate temporary password
            import string
            import random
            temp_password = ''.join(random.choices(string.ascii_letters + string.digits, k=12))
            
            admin_user.set_password(temp_password)
            db.session.commit()
            
            flash(f'Senha resetada! Nova senha temporária: {temp_password}', 'warning')
        else:
            flash('Administrador não encontrado', 'error')
    except Exception as e:
        db.session.rollback()
        flash('Erro ao resetar senha', 'error')
        logging.error(f"Error resetting password: {e}")
    
    return redirect(url_for('admin_users'))

@app.route('/admin/delete_user', methods=['POST'])
@admin_required
def admin_delete_user():
    
    user_id = request.form.get('user_id')
    
    try:
        user = User.query.get(user_id)
        if user:
            user_name = user.nome
            
            # Delete related data first (cascade)
            # Get all orders for this user (as prestador and cliente)
            orders_prestador = OrdemServico.query.filter_by(prestador_id=user.id).all()
            orders_cliente = OrdemServico.query.filter_by(cliente_id=user.id).all()
            all_orders = orders_prestador + orders_cliente
            
            for order in all_orders:
                # Delete token transactions for this order
                # Transações agora são gerenciadas por WalletTransaction
                pass
                # Delete regular transactions for this order
                # Transações agora são gerenciadas por WalletTransaction
                pass
            
            # Delete user's token transactions (not related to orders)
            # Transações agora são gerenciadas por WalletTransaction
            pass
            
            # Wallet digital não precisa ser deletada, será limpa automaticamente
            
            # Delete orders where user is prestador
            OrdemServico.query.filter_by(prestador_id=user.id).delete()
            
            # Delete orders where user is client
            OrdemServico.query.filter_by(cliente_id=user.id).delete()
            
            # Delete the user
            db.session.delete(user)
            db.session.commit()
            
            flash(f'Usuário {user_name} excluído permanentemente!', 'success')
        else:
            flash('Usuário não encontrado', 'error')
    except Exception as e:
        db.session.rollback()
        flash('Erro ao excluir usuário', 'error')
        logging.error(f"Error deleting user: {e}")
    
    return redirect(url_for('admin_users'))

@app.route('/delete_prestador_account', methods=['POST'])
@require_prestador
def delete_prestador_account():
    
    # Check current role instead of user_type for role-switching support
    user = User.query.get(session['user_id'])
    current_role = SessionManager.get_current_role()
    
    if current_role != 'prestador':
        flash('Você precisa estar no papel de Prestador para excluir sua conta', 'warning')
        return redirect(url_for('cliente'))
    
    user_id = session['user_id']
    
    try:
        user = User.query.get(user_id)
        if user and user.user_type == 'prestador':
            user_name = user.nome
            
            # Delete related data first (cascade)
            # Delete transactions related to user's orders
            orders = OrdemServico.query.filter_by(prestador_id=user.id).all()
            for order in orders:
                # Delete transactions for this order
                # Transações agora são gerenciadas por WalletTransaction
                pass
            
            # Delete orders where user is prestador
            OrdemServico.query.filter_by(prestador_id=user.id).delete()
            
            # Delete orders where user is client
            OrdemServico.query.filter_by(cliente_id=user.id).delete()
            
            # Delete the user
            db.session.delete(user)
            db.session.commit()
            
            # Clear session
            session.clear()
            
            flash(f'Conta de {user_name} excluída permanentemente. Esperamos vê-lo novamente!', 'info')
            return redirect(url_for('index'))
            
        else:
            flash('Erro: conta não encontrada ou não autorizada', 'error')
            return redirect(url_for('prestador'))
            
    except Exception as e:
        db.session.rollback()
        flash('Erro ao excluir conta. Tente novamente.', 'error')
        logging.error(f"Error deleting prestador account: {e}")
        return redirect(url_for('prestador'))

@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        if not email:
            flash('Email é obrigatório', 'error')
            return render_template('forgot_password.html')
        
        user = User.query.filter_by(email=email).first()
        if user:
            # Generate a simple temporary password
            import secrets
            temp_password = secrets.token_urlsafe(8)
            user.set_password(temp_password)
            db.session.commit()
            
            flash(f'Nova senha temporária: {temp_password}. Anote e faça login para alterar.', 'success')
            return redirect(url_for('login'))
        else:
            flash('Email não encontrado', 'error')
    
    return render_template('forgot_password.html')

@app.route('/change_password', methods=['GET', 'POST'])
@require_login
def change_password():
    
    if request.method == 'POST':
        current_password = request.form.get('current_password')
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')
        
        if not all([current_password, new_password, confirm_password]):
            flash('Todos os campos são obrigatórios', 'error')
            return render_template('change_password.html')
        
        if new_password != confirm_password:
            flash('A nova senha e confirmação não coincidem', 'error')
            return render_template('change_password.html')
        
        if len(new_password) < 6:
            flash('A nova senha deve ter pelo menos 6 caracteres', 'error')
            return render_template('change_password.html')
        
        user = User.query.get(session['user_id'])
        if not user.check_password(current_password):
            flash('Senha atual incorreta', 'error')
            return render_template('change_password.html')
        
        user.set_password(new_password)
        db.session.commit()
        
        flash('Senha alterada com sucesso!', 'success')
        if user.user_type == 'prestador':
            return redirect(url_for('prestador'))
        else:
            return redirect(url_for('cliente'))
    
    return render_template('change_password.html')

@app.route('/admin/change_user_password', methods=['POST'])
@admin_required
def admin_change_user_password():
    
    user_id = request.form.get('user_id')
    new_password = request.form.get('new_password')
    
    if not user_id or not new_password:
        flash('Dados obrigatórios não fornecidos', 'error')
        return redirect(url_for('admin_users'))
    
    if len(new_password) < 6:
        flash('A senha deve ter pelo menos 6 caracteres', 'error')
        return redirect(url_for('admin_users'))
    
    try:
        user = User.query.get(user_id)
        if user:
            user.set_password(new_password)
            db.session.commit()
            flash(f'Senha do usuário {user.nome} alterada com sucesso!', 'success')
        else:
            flash('Usuário não encontrado', 'error')
    except Exception as e:
        db.session.rollback()
        flash('Erro ao alterar senha', 'error')
        logging.error(f"Error changing user password: {e}")
    
    return redirect(url_for('admin_users'))

@app.route('/admin/tokens')
@admin_required
def admin_tokens():
    """Página de gestão de tokens"""
    
    # Import necessário no topo da função
    from wallet_models import Wallet, WalletTransaction
    
    # Get admin's token balance from ADMIN-MASTER-WALLET
    admin_id = session['admin_id']
    admin = AdminUser.query.get(admin_id)
    admin_token_balance = 0
    if admin:
        # Buscar saldo direto da wallet administrativa
        admin_wallet = Wallet.query.filter_by(wallet_address='ADMIN-MASTER-WALLET').first()
        if admin_wallet:
            admin_token_balance = float(admin_wallet.balance_available)
        else:
            # Criar wallet admin se não existir
            admin_wallet = Wallet(
                wallet_address='ADMIN-MASTER-WALLET',
                wallet_type='ADMIN',
                owner_id=0,
                balance_available=1000000.00,
                balance_locked=0,
                is_active=True
            )
            db.session.add(admin_wallet)
            db.session.commit()
            admin_token_balance = 1000000.00
            logging.info("Created ADMIN-MASTER-WALLET with initial balance")
    
    # Buscar todas as transações de tokens
    # Usar WalletTransaction em vez de TransacaoToken
    transacoes_tokens = WalletTransaction.query.order_by(WalletTransaction.created_at.desc()).limit(25).all()
    
    # Estatísticas detalhadas (CORRIGIDO: usar dados reais de tokens)
    stats = {
        'total_criado': db.session.query(db.func.sum(WalletTransaction.amount)).filter(
            WalletTransaction.transaction_type == 'mint'
        ).scalar() or 0,
        'total_circulacao': db.session.query(
            db.func.sum(Wallet.balance_available + Wallet.balance_locked)
        ).scalar() or 0,
        'total_bloqueado': db.session.query(db.func.sum(Wallet.balance_locked)).scalar() or 0,
        'total_transacoes': 0,  # Transações antigas removidas
        'total_transacoes_tokens': WalletTransaction.query.count(),
        'admin_token_balance': admin_token_balance
    }
    
    return render_template('admin_tokens.html', 
                         transacoes_tokens=transacoes_tokens,
                         stats=stats)

@app.route('/admin/criar_tokens', methods=['POST'])
@admin_required
def admin_criar_tokens():
    """PDR v3 - RF043: Emite novos tokens seguindo sistema contábil correto"""
    
    quantidade = request.form.get('quantidade')
    descricao = request.form.get('descricao', 'Emissão de novos tokens no sistema')
    
    try:
        # CORREÇÃO: Tratar valores formatados em português
        valor_limpo = quantidade.replace('.', '').replace(',', '.')
        quantidade = float(valor_limpo)
        admin_id = session.get('admin_id')
        
        if not admin_id:
            flash('❌ Sessão administrativa inválida. Faça login novamente.', 'error')
            return redirect(url_for('admin_login'))
        
        # Buscar carteira admin diretamente
        admin_wallet = WalletService.get_admin_wallet()
        if not admin_wallet:
            flash('❌ Carteira administrativa não encontrada', 'error')
            return redirect(url_for('admin_tokens'))
        
        # Emitir tokens usando mint_tokens (owner_id=0 para carteira master)
        sucesso, mensagem = WalletService.mint_tokens(
            0,  # owner_id=0 para carteira master admin
            quantidade,
            descricao
        )
        
        if sucesso:
            db.session.commit()
            flash(mensagem, 'success')
            logging.info(f"Admin {admin_id} emitiu {quantidade} tokens: {descricao}")
        else:
            flash(f'❌ Erro na emissão: {mensagem}', 'error')
            logging.error(f"Falha na emissão de tokens: {mensagem}")
        
    except ValueError:
        flash('❌ Quantidade inválida', 'error')
    except Exception as e:
        db.session.rollback()
        flash('❌ Erro interno na emissão de tokens', 'error')
        logging.error(f"Erro na emissão de tokens: {e}")
    
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/auditoria_sistema', methods=['GET', 'POST'])
@admin_required
def admin_auditoria_sistema():
    """PDR v3 - RF048: Auditoria automática do sistema de tokens"""
    
    if request.method == 'POST':
        acao = request.form.get('acao')
        
        if acao == 'executar_auditoria':
            relatorio = WalletService.audit_system_balances()
            flash('🔍 Auditoria executada com sucesso!', 'success')
            return render_template('admin_auditoria.html', relatorio=relatorio)
        
        elif acao == 'rebalancear_sistema':
            # SEGURANÇA: NUNCA executar rebalanceamento sem aprovação explícita!
            # Essa ação foi REMOVIDA por segurança
            flash('❌ OPERAÇÃO BLOQUEADA: Rebalanceamento só pode ser feito via página específica com aprovação explícita!', 'error')
            logging.critical(f"TENTATIVA BLOQUEADA: Admin {session.get('admin_id')} tentou rebalanceamento via rota insegura")
            
            # Re-executar auditoria após correção
            relatorio = WalletService.audit_system_balances()
            return render_template('admin_auditoria.html', relatorio=relatorio)
    
    # GET: Mostrar página inicial de auditoria
    return render_template('admin_auditoria.html', relatorio=None)

@app.route('/admin/disputas')
@admin_required
def admin_disputas():
    """Painel administrativo para visualizar e mediar disputas"""
    
    # Buscar ordens contestadas e em mediação
    disputas = OrdemServico.query.filter(
        OrdemServico.status.in_(['contestado', 'em_mediacao'])
    ).order_by(OrdemServico.data_contestacao.desc()).all()
    
    return render_template('admin_disputas.html', disputas=disputas)


@app.route('/admin/wallets')
@admin_required
def admin_wallets():
    """Dashboard de carteiras para admin - CORRIGIDO"""
    from wallet_models import Wallet, WalletTransaction
    # RF007: imports já disponíveis do início do arquivo
    
    # Buscar todas as carteiras (com proteção para created_at NULL)
    wallets = Wallet.query.order_by(db.desc(db.func.coalesce(Wallet.created_at, db.func.now()))).all()
    
    # Estatísticas (com proteção contra valores NULL)
    total_wallets = len(wallets)
    total_balance = sum(w.get_total_balance() for w in wallets if w and hasattr(w, 'get_total_balance'))
    total_locked = sum(w.balance_locked for w in wallets if w and w.balance_locked)
    
    # Buscar carteiras de escrow ativas (CORRIGIDO)
    active_escrows = EscrowWallet.query.filter_by(status=EscrowStatus.ATIVA).all()
    
    # CORREÇÃO CRÍTICA: Buscar saldo real das carteiras Wallet, não o campo amount
    total_in_escrow = 0
    for escrow in active_escrows:
        escrow_wallet = Wallet.query.filter_by(wallet_address=escrow.wallet_address).first()
        if escrow_wallet:
            total_in_escrow += escrow_wallet.balance_available + escrow_wallet.balance_locked
    
    stats = {
        'total_wallets': total_wallets,
        'total_balance': total_balance,
        'total_locked': total_locked,
        'total_in_escrow': total_in_escrow,
        'active_escrows': len(active_escrows)
    }
    
    return render_template('admin/wallets_dashboard.html',
                         wallets=wallets,
                         stats=stats,
                         active_escrows=active_escrows)

@app.route('/admin/resolver_disputa', methods=['POST'])
@admin_required
def admin_resolver_disputa():
    """Admin resolve disputa - decide a favor do prestador ou cliente"""
    
    ordem_id = request.form.get('ordem_id')
    decisao = request.form.get('decisao')  # 'prestador' ou 'cliente'
    resolucao_admin = request.form.get('resolucao_admin', '')
    admin_id = session['admin_id']
    
    try:
        ordem = OrdemServico.query.get(ordem_id)
        if not ordem or ordem.status not in ['contestado', 'em_mediacao']:
            flash('Ordem não encontrada ou não está em disputa', 'error')
            return redirect(url_for('admin_disputas'))
        
        if decisao not in ['prestador', 'cliente']:
            flash('Decisão inválida', 'error')
            return redirect(url_for('admin_disputas'))
        
        if not resolucao_admin.strip():
            flash('Resolução administrativa é obrigatória', 'error')
            return redirect(url_for('admin_disputas'))
        
        prestador = User.query.get(ordem.prestador_id)
        
        # Registrar resolução administrativa
        ordem.status = 'em_mediacao'  # Primeiro marca como em mediação
        ordem.resolucao_admin = resolucao_admin
        ordem.resolvido_por_admin = admin_id
        ordem.data_resolucao_admin = datetime.now()
        
        # Calculate fees for financial operations
        taxa_config = Configuracao.query.filter_by(chave='taxa_transacao').first()
        taxa_transacao = float(taxa_config.valor) / 100 if taxa_config else 0.035
        valor_taxa_servico = float(ordem.valor) * taxa_transacao
        
        # CORREÇÃO: Para contestações, usar taxa de contestação (15%), não taxa de penalidade (10%)
        taxa_contestacao_config = Configuracao.query.filter_by(chave='taxa_contestacao').first()
        taxa_contestacao = float(taxa_contestacao_config.valor) / 100 if taxa_contestacao_config else 0.15
        valor_taxa_contestacao = float(ordem.valor) * taxa_contestacao
        tokens_garantia_bloqueados = valor_taxa_contestacao  # Penalidade = taxa de contestação
        
        if decisao == 'prestador':
            # Decisão a favor do prestador - Cliente perde contestação
            ordem.status = 'finalizado'
            
            if prestador and ordem.cliente_id:
                cliente = User.query.get(ordem.cliente_id)
                if cliente:
                    # 1. Transferir pagamento DA GARANTIA do cliente para prestador (valor líquido após taxa de serviço)
                    valor_liquido_prestador = float(ordem.valor) - valor_taxa_servico
                    sucesso_pagamento, _ = WalletService.transfer_tokens_from_guarantee(
                        ordem.cliente_id,
                        ordem.prestador_id,
                        valor_liquido_prestador,
                        f'Pagamento por decisão administrativa a favor do prestador - OS #{ordem.id}',
                        ordem.id
                    )
                    
                    # 2. Transferir taxa de serviço (5%) DA GARANTIA do cliente para admin
                    admin = AdminUser.query.filter_by(papel='admin').first()
                    admin_user = User.query.filter_by(email=admin.email).first() if admin else None
                    
                    if admin_user:
                        sucesso_taxa, _ = WalletService.transfer_tokens_from_guarantee(
                            ordem.cliente_id,
                            admin_user.id,
                            valor_taxa_servico,
                            f'Taxa de serviço (5%) - decisão administrativa - OS #{ordem.id}',
                            ordem.id
                        )
                    
                    # 3. Taxa de contestação (15%) fica com o admin como penalidade do cliente
                    taxa_contestacao_config = Configuracao.query.filter_by(chave='taxa_contestacao').first()
                    taxa_contestacao = float(taxa_contestacao_config.valor) / 100 if taxa_contestacao_config else 0.15
                    valor_taxa_contestacao = float(ordem.valor) * taxa_contestacao
                    
                    if admin_user:
                        sucesso_penalidade, _ = WalletService.transfer_tokens_from_guarantee(
                            ordem.cliente_id,
                            admin_user.id,
                            valor_taxa_contestacao,
                            f'Penalidade por contestação perdida (15%) - OS #{ordem.id}',
                            ordem.id
                        )
                    
                    # 4. Liberar garantia do prestador (prestador ganhou, não paga penalidade)
                    prestador_wallet = WalletService.get_user_wallet(ordem.prestador_id)
                    garantia_prestador = prestador.get_tokens_blocked_for_order(ordem.id)
                    if garantia_prestador > 0:
                        WalletService.release_tokens_guarantee(
                            prestador_wallet,
                            garantia_prestador,
                            f'Liberação de garantia - ganhou disputa - OS #{ordem.id}',
                            ordem.id
                        )
                    
                    if sucesso_pagamento:
                        # Update financial data
                        ordem.taxa_paga = valor_taxa_servico
                        ordem.valor_recebido = valor_liquido_prestador
                        
                        # Record transactions
                        # Pagamento e taxa via sistema de tokens já processados
                        logging.info(f'Mediação decidida: Prestador recebeu {valor_liquido_prestador}, Taxa: {valor_taxa_servico} tokens')
                        
                        flash(f'Disputa resolvida a favor do prestador. Pagamento de {valor_liquido_prestador:.2f} tokens transferido. Taxa de {valor_taxa_servico:.2f} tokens cobrada.', 'success')
                    else:
                        flash('Erro ao processar pagamento para prestador', 'error')
                        return redirect(url_for('admin_disputas'))
                else:
                    flash('Cliente não encontrado', 'error')
                    return redirect(url_for('admin_disputas'))
            else:
                flash('Erro: Prestador ou cliente não encontrado', 'error')
                return redirect(url_for('admin_disputas'))
                
        else:  # decisao == 'cliente'
            # Decisão a favor do cliente - Prestador perde e paga penalidade + taxa de serviço
            ordem.status = 'cancelado'
            
            if prestador:
                # Calcular penalidade (15%) e taxa de serviço (5%)
                taxa_contestacao_config = Configuracao.query.filter_by(chave='taxa_contestacao').first()
                taxa_contestacao = float(taxa_contestacao_config.valor) / 100 if taxa_contestacao_config else 0.15
                penalidade_prestador = float(ordem.valor) * taxa_contestacao
                
                taxa_servico_config = Configuracao.query.filter_by(chave='taxa_transacao').first()
                taxa_servico = float(taxa_servico_config.valor) / 100 if taxa_servico_config else 0.05
                valor_taxa_servico = float(ordem.valor) * taxa_servico
                
                # Total que o prestador paga: penalidade (15%) + taxa serviço (5%) = 20%
                total_prestador_paga = penalidade_prestador + valor_taxa_servico
                
                # Transferir penalidade + taxa da garantia do prestador para admin
                admin = AdminUser.query.filter_by(papel='admin').first()
                admin_user = User.query.filter_by(email=admin.email).first() if admin else None
                
                if admin_user:
                    prestador_wallet = WalletService.get_user_wallet(ordem.prestador_id)
                    
                    # Transferir penalidade (15%)
                    sucesso_penalidade, _ = WalletService.transfer_tokens_from_guarantee(
                        ordem.prestador_id,
                        admin_user.id,
                        penalidade_prestador,
                        f'Penalidade por perder contestação (15%) - OS #{ordem.id}',
                        ordem.id
                    )
                    
                    # Transferir taxa de serviço (5%)
                    sucesso_taxa, _ = WalletService.transfer_tokens_from_guarantee(
                        ordem.prestador_id,
                        admin_user.id,
                        valor_taxa_servico,
                        f'Taxa de serviço por perder contestação (5%) - OS #{ordem.id}',
                        ordem.id
                    )
                    
                    # Liberar o restante da garantia do prestador
                    garantia_prestador = prestador.get_tokens_blocked_for_order(ordem.id)
                    restante_garantia = garantia_prestador - total_prestador_paga
                    if restante_garantia > 0:
                        WalletService.release_tokens_guarantee(
                            prestador_wallet,
                            restante_garantia,
                            f'Liberação parcial de garantia após penalidades - OS #{ordem.id}',
                            ordem.id
                        )
                
                logging.info(f'Penalidade de {penalidade_prestador} tokens aplicada ao prestador')
                
                # Devolver TODOS os tokens bloqueados do cliente (valor + taxa de contestação)
                if ordem.cliente_id:
                    cliente_wallet = WalletService.get_user_wallet(ordem.cliente_id)
                    if cliente_wallet:
                        # Cliente recebe de volta: valor do serviço + taxa de contestação
                        valor_taxa_contestacao = float(ordem.valor) * taxa_contestacao
                        valor_total_devolucao = float(ordem.valor) + valor_taxa_contestacao
                        
                        # Liberar todos os tokens do cliente
                        sucesso_liberacao, _ = WalletService.release_tokens_guarantee(
                            cliente_wallet,
                            valor_total_devolucao,
                            f'Devolução total por ganhar contestação - OS #{ordem.id}',
                            ordem.id
                        )
                        
                        if sucesso_liberacao:
                            logging.info(f"Tokens {valor_total_devolucao} devolvidos para cliente {ordem.cliente_id} - ordem contestada ganha")
                        else:
                            logging.error(f"Erro ao devolver tokens para cliente {ordem.cliente_id} - ordem {ordem.id}")
                
                ordem.valor_recebido = 0  # Prestador não recebe nada
                
                flash(f'Disputa resolvida a favor do cliente. Prestador pagou {total_prestador_paga:.2f} tokens (15% penalidade + 5% taxa). Valor de {ordem.valor:.2f} tokens devolvido ao cliente.', 'info')
        
        db.session.commit()
        
    except Exception as e:
        db.session.rollback()
        flash('Erro ao resolver disputa', 'error')
        logging.error(f"Error resolving dispute: {e}")
    
    return redirect(url_for('admin_disputas'))

def handle_redirect_after_purchase(return_to, link_id, current_role):
    """Helper function to handle redirects after token purchase"""
    if return_to == 'order_acceptance' and link_id:
        return redirect(url_for('order_acceptance_page', link_id=link_id))
    elif current_role == 'prestador':
        return redirect(url_for('prestador'))
    else:
        return redirect(url_for('cliente'))

@app.route('/comprar_tokens')
@require_login
def comprar_tokens():
    """Página de compra de tokens"""
    
    user = User.query.get(session['user_id'])
    current_role = SessionManager.get_current_role()
    
    # Get query parameters for redirect after purchase
    return_to = request.args.get('return_to')
    link_id = request.args.get('link_id')
    
    # Calculate suggested amount if returning from order acceptance
    suggested_amount = 0
    order_details = None
    
    if return_to == 'order_acceptance' and link_id:
        try:
            # Find order by link_id
            ordem = OrdemServico.query.filter_by(link_id=link_id).first()
            if ordem:
                from services.tax_calculator import TaxCalculator
                client_needed = TaxCalculator.calculate_client_total_needed(float(ordem.valor))
                
                current_balance = user.get_saldo_tokens()
                tokens_needed = client_needed['total_needed'] - current_balance
                
                if tokens_needed > 0:
                    suggested_amount = tokens_needed
                    order_details = {
                        'service_value': client_needed['service_value'],
                        'contestation_fee': client_needed['contestation_fee'],
                        'total_needed': client_needed['total_needed'],
                        'current_balance': current_balance,
                        'tokens_missing': tokens_needed
                    }
        except Exception as e:
            logging.error(f"Error calculating suggested amount: {e}")
    
    # Get admin token balance for display
    admin = AdminUser.query.filter_by(papel='admin').first()
    admin_balance = 0
    if admin:
        admin_user = User.query.filter_by(email=admin.email).first()
        if admin_user:
            admin_balance = admin_user.get_saldo_tokens()
    
    return render_template('comprar_tokens.html', 
                         user=user, 
                         current_role=current_role,
                         admin_balance=admin_balance,
                         return_to=return_to,
                         link_id=link_id,
                         suggested_amount=suggested_amount,
                         order_details=order_details)

@app.route('/buy_tokens', methods=['POST'])
@require_login
def buy_tokens():
    
    # Anyone can buy tokens - both clients and service providers need them
    user = User.query.get(session['user_id'])
    current_role = SessionManager.get_current_role()
    
    user_id = session['user_id']
    token_amount = request.form.get('token_amount')
    
    # Get redirect parameters
    return_to = request.form.get('return_to')
    link_id = request.form.get('link_id')
    
    try:
        # CORREÇÃO: Tratar valores formatados em português
        valor_limpo = token_amount.replace('.', '').replace(',', '.')
        amount = float(valor_limpo)
        if amount < 1 or amount > 10000:
            flash('Quantidade deve ser entre 1 e 10.000 tokens', 'error')
            return handle_redirect_after_purchase(return_to, link_id, current_role)
        
        user = User.query.get(user_id)
        
        # CORREÇÃO: Usar ADMIN-MASTER-WALLET diretamente (Regra #0)
        # Admin NÃO É usuário comum - usar carteira master
        from services.wallet_service import WalletService
        admin_wallet = WalletService.get_admin_wallet()
        if not admin_wallet:
            flash('Erro do sistema: carteira administrativa não encontrada', 'error')
            return handle_redirect_after_purchase(return_to, link_id, current_role)
        
        # PDR v3 - RF044: Usar sistema oficial de venda de tokens
        sucesso, mensagem = WalletService.sell_tokens_to_user(
            user_id=user_id,
            amount=amount,
            description=f'Compra oficial de tokens por {user.nome}'
        )
        
        if not sucesso:
            flash(f'❌ Erro na compra: {mensagem}', 'error')
            return handle_redirect_after_purchase(return_to, link_id, current_role)
        
        # Commit the transaction to save changes
        db.session.commit()
        
        # Get updated balance for display
        novo_saldo = user.get_saldo_tokens()
        flash(f'✅ {amount:.2f} tokens adquiridos com sucesso! Novo saldo: {novo_saldo:.2f} TC', 'success')
        logging.info(f"Token purchase: User {user.nome} bought {amount} tokens from admin. New balance: {novo_saldo}")
        
    except ValueError:
        flash('Quantidade inválida', 'error')
    except Exception as e:
        db.session.rollback()
        flash('Erro ao comprar tokens. Tente novamente.', 'error')
        logging.error(f"Error buying tokens: {e}")
    
    # Redirect back based on return_to parameters or default dashboard
    return handle_redirect_after_purchase(return_to, link_id, current_role)

@app.route('/vender_tokens')
@require_login
def vender_tokens():
    """Página de venda/saque de tokens"""
    
    user = User.query.get(session['user_id'])
    current_role = SessionManager.get_current_role()
    
    # Get admin token balance to show how many tokens admin can buy back
    admin = AdminUser.query.filter_by(papel='admin').first()
    admin_balance = 0
    if admin:
        admin_user = User.query.filter_by(email=admin.email).first()
        if admin_user:
            admin_balance = admin_user.get_saldo_tokens()
    
    return render_template('vender_tokens.html', 
                         user=user, 
                         current_role=current_role,
                         admin_balance=admin_balance)

@app.route('/sell_tokens', methods=['POST'])
@require_login
def sell_tokens():
    """Venda de tokens do usuário para o admin (CIRCULAÇÃO)"""
    
    user = User.query.get(session['user_id'])
    current_role = SessionManager.get_current_role()
    
    user_id = session['user_id']
    token_amount = request.form.get('token_amount')
    
    try:
        # CORREÇÃO: Tratar valores formatados em português
        valor_limpo = token_amount.replace('.', '').replace(',', '.')
        amount = float(valor_limpo)
        if amount < 1 or amount > 10000:
            flash('Quantidade deve ser entre 1 e 10.000 tokens', 'error')
            return redirect(url_for('vender_tokens'))
        
        user = User.query.get(user_id)
        
        # Check if user has sufficient tokens to sell
        user_balance = user.get_saldo_tokens()
        if user_balance < amount:
            flash(f'Saldo insuficiente! Você possui apenas {user_balance:.2f} tokens disponíveis', 'error')
            return redirect(url_for('vender_tokens'))
        
        # CORREÇÃO: Usar ADMIN-MASTER-WALLET diretamente (Regra #0)
        # Admin NÃO É usuário comum - usar carteira master
        from services.wallet_service import WalletService
        from wallet_models import Wallet
        
        # Get wallets using WalletService
        user_wallet = WalletService.get_user_wallet(user_id)
        admin_wallet = WalletService.get_admin_wallet()  # Usar carteira master diretamente
        
        if not admin_wallet:
            flash('Erro do sistema: carteira administrativa não encontrada', 'error')
            return redirect(url_for('vender_tokens'))
        
        # Se usuário não tem carteira, criar uma
        if not user_wallet:
            from wallet_models import WalletType
            user_wallet = WalletService.create_wallet(
                WalletType.USER,
                user_id,
                user.cpf or '00000000000'
            )
            if not user_wallet:
                flash('Erro: não foi possível criar carteira para o usuário', 'error')
                return redirect(url_for('vender_tokens'))
        
        # Admin wallet já deve existir (ADMIN-MASTER-WALLET)
        # Se não existe, é problema de inicialização do sistema
        
        # Verificação final (não deveria mais dar erro)
        if not user_wallet or not admin_wallet:
            flash('Erro: carteiras não encontradas após tentativa de criação', 'error')
            logging.error(f"Carteiras não encontradas: user_wallet={user_wallet}, admin_wallet={admin_wallet}")
            return redirect(url_for('vender_tokens'))
        
        sucesso, mensagem = WalletService.transfer(
            from_wallet=user_wallet,
            to_wallet=admin_wallet,
            amount=amount,
            description=f'Venda de tokens para o administrador (saque) - {user.nome}',
            order_id=None
        )
        
        if not sucesso:
            flash(f'Erro ao vender tokens: {mensagem}', 'error')
            return redirect(url_for('vender_tokens'))
        
        new_user_balance = user.get_saldo_tokens()
        flash(f'✓ {amount:.2f} tokens vendidos com sucesso! Novo saldo: {new_user_balance:.2f} Tokens. Valores serão transferidos via PIX.', 'success')
        logging.info(f"Token sellback: User {user.nome} sold {amount} tokens to admin. New balance: {new_user_balance}")
        
    except ValueError:
        flash('Quantidade inválida', 'error')
    except Exception as e:
        db.session.rollback()
        flash('Erro ao vender tokens. Tente novamente.', 'error')
        logging.error(f"Error selling tokens: {e}")
    
    # Redirect back to appropriate dashboard
    if current_role == 'prestador':
        return redirect(url_for('prestador'))
    else:
        return redirect(url_for('cliente'))

@app.route('/withdraw_tokens', methods=['POST'])
@require_prestador
def withdraw_tokens():
    
    # Check current role instead of user_type for role-switching support
    user = User.query.get(session['user_id'])
    current_role = SessionManager.get_current_role()
    
    if current_role != 'prestador':
        flash('Você precisa estar no papel de Prestador para sacar tokens', 'warning')
        return redirect(url_for('cliente'))
    
    user_id = session['user_id']
    withdraw_amount = request.form.get('withdraw_amount')
    
    try:
        amount = float(withdraw_amount)
        user = User.query.get(user_id)
        
        if not user.chave_pix:
            flash('Cadastre uma chave PIX antes de sacar tokens', 'error')
            return redirect(url_for('prestador'))
        
        if amount < 1:
            flash('Quantidade mínima para saque é 1 token', 'error')
            return redirect(url_for('prestador'))
        
        if not user.has_sufficient_tokens(amount):
            flash('Saldo insuficiente de tokens', 'error')
            return redirect(url_for('prestador'))
        
        # RF005: Remove tokens using WalletService transfer to admin
        from services.wallet_service import WalletService
        user_wallet = WalletService.get_user_wallet(user.id)
        admin_wallet = WalletService.get_admin_wallet()
        
        if not user_wallet or not admin_wallet:
            flash('❌ Erro do sistema: carteiras não encontradas', 'error')
            return redirect(url_for('vender_tokens'))
        
        success_transfer, msg_transfer = WalletService.transfer_funds(
            user_wallet, admin_wallet, amount,
            f'Saque de {amount} tokens via PIX', None
        )
        
        if not success_transfer:
            flash('Erro ao processar saque. Verifique seu saldo.', 'error')
            return redirect(url_for('prestador'))
        
        # Commit the transaction to save changes
        db.session.commit()
        
        flash(f'Saque processado! R$ {amount:.2f} serão enviados para sua chave PIX. Novo saldo: {new_balance:.2f} Tokens', 'success')
        
    except ValueError:
        flash('Quantidade inválida', 'error')
    except Exception as e:
        flash('Erro ao sacar tokens. Tente novamente.', 'error')
        logging.error(f"Error withdrawing tokens: {e}")
    
    return redirect(url_for('prestador'))

# API endpoints for AJAX requests
@app.route('/api/order_status/<int:order_id>')
def api_order_status(order_id):
    if 'user_id' not in session and 'admin_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    
    ordem = OrdemServico.query.get(order_id)
    
    if ordem:
        return jsonify({'status': ordem.status})
    
    return jsonify({'error': 'Order not found'}), 404

# === NOVOS ENDPOINTS AJAX PARA AUTO-REFRESH ===

@app.route('/api/user_data')
@require_login
def api_user_data():
    """Endpoint AJAX para obter dados atualizados do usuário"""
    user = SessionManager.get_current_user()
    current_role = SessionManager.get_current_role()
    
    if not user:
        return jsonify({'error': 'Usuário não encontrado'}), 404
    
    try:
        # Dados básicos do usuário
        saldo_tokens = user.get_saldo_tokens()
        saldo_garantia = user.get_saldo_garantia()
        total_tokens = saldo_tokens + saldo_garantia
        
        # Estatísticas baseadas no papel atual
        if current_role == 'prestador':
            # Dados específicos do prestador
            orders = OrdemServico.query.filter_by(prestador_id=user.id).order_by(OrdemServico.created_at.desc()).limit(5).all()
            convites_aceitos = ConvitePrestador.query.filter_by(prestador_cadastrado_id=user.id, status='usado', ordem_gerada_id=None).all()
            
            orders_data = []
            for order in orders:
                orders_data.append({
                    'id': order.id,
                    'descricao': order.descricao,
                    'valor': float(order.valor),
                    'status': order.status,
                    'cliente_nome': order.cliente.nome if order.cliente else 'N/A',
                    'created_at': order.created_at.strftime('%d/%m/%Y %H:%M')
                })
                
            return jsonify({
                'saldo_tokens': saldo_tokens,
                'saldo_garantia': saldo_garantia,
                'total_tokens': total_tokens,
                'orders': orders_data,
                'convites_aceitos': len(convites_aceitos),
                'role': 'prestador'
            })
            
        else:  # cliente
            # Dados específicos do cliente
            orders = OrdemServico.query.filter_by(cliente_id=user.id).order_by(OrdemServico.created_at.desc()).limit(5).all()
            pending_orders = OrdemServico.query.filter(
                OrdemServico.cliente_phone == user.phone,
                OrdemServico.cliente_id.is_(None),
                OrdemServico.status == 'pendente'
            ).all()
            
            orders_data = []
            for order in orders:
                orders_data.append({
                    'id': order.id,
                    'descricao': order.descricao,
                    'valor': float(order.valor),
                    'status': order.status,
                    'prestador_nome': order.prestador.nome if order.prestador else 'N/A',
                    'created_at': order.created_at.strftime('%d/%m/%Y %H:%M')
                })
                
            return jsonify({
                'saldo_tokens': saldo_tokens,
                'saldo_garantia': saldo_garantia,
                'total_tokens': total_tokens,
                'orders': orders_data,
                'pending_orders': len(pending_orders),
                'role': 'cliente'
            })
            
    except Exception as e:
        logging.error(f"Error fetching user data: {e}")
        return jsonify({'error': 'Erro interno do servidor'}), 500


@app.route('/api/admin_stats')
def api_admin_stats():
    """Endpoint AJAX para obter estatísticas administrativas atualizadas"""
    # Verificar se é admin
    if 'admin_id' not in session:
        return jsonify({'error': 'Acesso negado'}), 401
        
    try:
        # Estatísticas gerais
        total_users = User.query.count()
        total_orders = OrdemServico.query.count()
        # Usar WalletTransaction para contar transações
        from wallet_models import WalletTransaction
        total_transactions = WalletTransaction.query.count()
        
        # Estatísticas de tokens - buscar da wallet administrativa
        admin_tokens = 0
        admin_wallet = Wallet.query.filter_by(wallet_address='ADMIN-MASTER-WALLET').first()
        if admin_wallet:
            admin_tokens = float(admin_wallet.balance_available)
        
        # Ordens recentes
        recent_orders = OrdemServico.query.order_by(OrdemServico.created_at.desc()).limit(10).all()
        orders_data = []
        
        for order in recent_orders:
            orders_data.append({
                'id': order.id,
                'descricao': order.descricao[:30] + '...' if len(order.descricao) > 30 else order.descricao,
                'valor': float(order.valor),
                'status': order.status,
                'prestador_nome': order.prestador.nome if order.prestador else 'N/A',
                'cliente_nome': order.cliente.nome if order.cliente else 'Pendente',
                'created_at': order.created_at.strftime('%d/%m/%Y %H:%M')
            })
        
        return jsonify({
            'total_users': total_users,
            'total_orders': total_orders,
            'total_transactions': total_transactions,
            'admin_tokens': admin_tokens,
            'recent_orders': orders_data
        })
        
    except Exception as e:
        logging.error(f"Error fetching admin stats: {e}")
        return jsonify({'error': 'Erro interno do servidor'}), 500

@app.route('/admin/correcao_seletiva', methods=['POST'])
@admin_required  
def admin_correcao_seletiva():
    """Aplica correções seletivas baseadas na escolha do usuário"""
    
    try:
        # Obter usuários selecionados para correção
        usuarios_selecionados = request.form.getlist('corrigir_usuario')
        
        if not usuarios_selecionados:
            flash('Nenhum usuário selecionado para correção', 'warning')
            return redirect(url_for('admin_auditoria'))
        
        from services.wallet_service import WalletService
        from wallet_models import WalletTransaction, Wallet
        from decimal import Decimal
        import uuid
        
        # Re-executar auditoria para obter dados atuais
        relatorio = WalletService.audit_system_balances()
        
        correcoes_aplicadas = []
        erros = []
        
        for user_id_str in usuarios_selecionados:
            user_id = int(user_id_str)
            
            # Encontrar a inconsistência para este usuário
            inconsistencia = None
            for inc in relatorio['inconsistencias']:
                if inc['user_id'] == user_id:
                    inconsistencia = inc
                    break
            
            if not inconsistencia:
                erros.append(f'Usuário ID {user_id} não encontrado na auditoria')
                continue
            
            if not inconsistencia.get('pode_corrigir', False):
                erros.append(f'Usuário {inconsistencia["nome"]} não pode ser corrigido automaticamente')
                continue
            
            # Aplicar correção
            diferenca = float(inconsistencia['diferenca'])
            nome_usuario = inconsistencia['nome']
            
            try:
                wallet = WalletService.get_user_wallet(user_id)
                if not wallet:
                    erros.append(f'Carteira não encontrada para {nome_usuario}')
                    continue
                
                # Gerar código único para rastreabilidade
                codigo_correcao = str(uuid.uuid4())[:8].upper()
                
                if diferenca > 0:
                    # Usuário tem mais tokens do que deveria - debitar excesso
                    wallet.balance_available -= Decimal(str(diferenca))
                    descricao = f'CORREÇÃO SELETIVA #{codigo_correcao}: Débito de excesso - {nome_usuario}'
                    tipo_transacao = 'correction_debit'
                else:
                    # Usuário tem menos tokens do que deveria - creditar faltante
                    wallet.balance_available += Decimal(str(abs(diferenca)))
                    descricao = f'CORREÇÃO SELETIVA #{codigo_correcao}: Crédito de faltante - {nome_usuario}'
                    tipo_transacao = 'correction_credit'
                
                # Registrar transação de correção
                transacao_correcao = WalletTransaction(
                    from_wallet_id=wallet.id if diferenca > 0 else None,
                    to_wallet_id=wallet.id if diferenca < 0 else None,
                    amount=Decimal(str(abs(diferenca))),
                    description=descricao,
                    transaction_type=tipo_transacao,
                    transaction_hash=f'CORRECTION-{codigo_correcao}'
                )
                transacao_correcao.confirm()
                
                db.session.add(transacao_correcao)
                
                correcoes_aplicadas.append({
                    'usuario': nome_usuario,
                    'valor': abs(diferenca),
                    'tipo': 'Débito' if diferenca > 0 else 'Crédito',
                    'codigo': codigo_correcao
                })
                
                logging.info(f"CORREÇÃO SELETIVA aplicada: {descricao} - Valor: {abs(diferenca)} TC")
                
            except Exception as e:
                erros.append(f'Erro ao corrigir {nome_usuario}: {str(e)}')
                logging.error(f"Erro na correção seletiva para usuário {user_id}: {e}")
                continue
        
        db.session.commit()
        
        # Preparar mensagem de resultado
        if correcoes_aplicadas:
            detalhes = []
            for correcao in correcoes_aplicadas:
                detalhes.append(f"• {correcao['usuario']}: {correcao['tipo']} de {correcao['valor']:.2f} TC (#{correcao['codigo']})")
            
            mensagem = f"Correções aplicadas com sucesso em {len(correcoes_aplicadas)} usuário(s):\n" + "\n".join(detalhes)
            flash(mensagem, 'success')
        
        if erros:
            mensagem_erro = "Erros encontrados:\n" + "\n".join(erros)
            flash(mensagem_erro, 'error')
        
        return redirect(url_for('admin_auditoria'))
        
    except Exception as e:
        db.session.rollback()
        logging.error(f"Erro na correção seletiva: {e}")
        flash('Erro ao processar correção seletiva', 'error')
        return redirect(url_for('admin_auditoria'))


