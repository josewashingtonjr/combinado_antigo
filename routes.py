import logging
from flask import render_template, request, redirect, url_for, session, flash, jsonify
from datetime import datetime
from app import app
from database import (
    get_user_by_email, create_user, get_admin_by_email, create_ordem_servico,
    get_ordem_by_link, get_orders_by_prestador, get_orders_by_cliente, 
    update_ordem_status, create_transacao, get_configuracao, update_configuracao,
    get_all_users, get_all_admin_users, get_user_by_id
)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        # Try regular user login first
        user = get_user_by_email(email)
        if user and user.check_password(password):
            session['user_id'] = user.id
            session['user_type'] = user.user_type
            session['user_name'] = user.nome
            
            if user.is_prestador():
                return redirect(url_for('prestador'))
            elif user.is_cliente():
                return redirect(url_for('cliente'))
            else:
                return redirect(url_for('dashboard'))
        
        flash('Email ou senha incorretos', 'error')
    
    return render_template('login.html')

@app.route('/admin_login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        admin = get_admin_by_email(email)
        if admin and admin.check_password(password):
            session['admin_id'] = admin.id
            session['admin_email'] = admin.email
            session['admin_papel'] = admin.papel
            
            return redirect(url_for('admin_dashboard'))
        
        flash('Email ou senha incorretos', 'error')
    
    return render_template('login.html', admin_mode=True)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        phone = request.form.get('phone')
        nome = request.form.get('nome')
        user_type = request.form.get('user_type', 'cliente')
        
        # Check if user exists
        existing_user = get_user_by_email(email)
        if existing_user:
            flash('Email já cadastrado', 'error')
            return render_template('register.html')
        
        # Create user
        user = create_user(email, password, phone, user_type, nome)
        if user:
            session['user_id'] = user.id
            session['user_type'] = user.user_type
            session['user_name'] = user.nome
            
            flash('Cadastro realizado com sucesso!', 'success')
            
            if user.is_prestador():
                return redirect(url_for('prestador'))
            else:
                return redirect(url_for('cliente'))
        else:
            flash('Erro ao criar conta', 'error')
    
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    user_type = session.get('user_type')
    if user_type == 'prestador':
        return redirect(url_for('prestador'))
    elif user_type == 'cliente':
        return redirect(url_for('cliente'))
    
    return render_template('dashboard.html')

@app.route('/prestador')
def prestador():
    if 'user_id' not in session or session.get('user_type') != 'prestador':
        return redirect(url_for('login'))
    
    user_id = session['user_id']
    orders = get_orders_by_prestador(user_id)
    
    return render_template('prestador.html', orders=orders)

@app.route('/cliente')
def cliente():
    if 'user_id' not in session or session.get('user_type') != 'cliente':
        return redirect(url_for('login'))
    
    user_id = session['user_id']
    orders = get_orders_by_cliente(user_id)
    
    return render_template('cliente.html', orders=orders)

@app.route('/criar_os', methods=['GET', 'POST'])
def criar_os():
    if 'user_id' not in session or session.get('user_type') != 'prestador':
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        prestador_id = session['user_id']
        cliente_phone = request.form.get('cliente_phone')
        descricao = request.form.get('descricao')
        valor = request.form.get('valor')
        data_agendada = request.form.get('data_agendada')
        plataforma_envio = request.form.get('plataforma_envio')
        
        try:
            # Convert datetime string to datetime object
            data_agendada_obj = datetime.strptime(data_agendada, '%Y-%m-%dT%H:%M')
            
            ordem = create_ordem_servico(
                prestador_id, cliente_phone, descricao, 
                float(valor), data_agendada_obj, plataforma_envio
            )
            
            if ordem:
                # Generate link for client
                client_link = url_for('visualizar_os', link_id=ordem.link_id, _external=True)
                flash(f'Ordem de Serviço criada! Link: {client_link}', 'success')
                return redirect(url_for('prestador'))
            else:
                flash('Erro ao criar ordem de serviço', 'error')
        
        except ValueError as e:
            flash('Dados inválidos fornecidos', 'error')
    
    return render_template('criar_os.html')

@app.route('/os/<link_id>')
def visualizar_os(link_id):
    ordem = get_ordem_by_link(link_id)
    if not ordem:
        flash('Ordem de Serviço não encontrada', 'error')
        return redirect(url_for('index'))
    
    # Get prestador info
    prestador = get_user_by_id(ordem.prestador_id)
    
    # Get platform configurations
    taxa_transacao = float(get_configuracao('taxa_transacao') or 3.5)
    taxa_penalidade = float(get_configuracao('taxa_penalidade_desistencia') or 10.0)
    
    return render_template('visualizar_os.html', 
                         ordem=ordem, 
                         prestador=prestador,
                         taxa_transacao=taxa_transacao,
                         taxa_penalidade=taxa_penalidade)

@app.route('/aceitar_os', methods=['POST'])
def aceitar_os():
    link_id = request.form.get('link_id')
    cliente_email = request.form.get('cliente_email')
    cliente_nome = request.form.get('cliente_nome')
    
    ordem = get_ordem_by_link(link_id)
    if not ordem:
        flash('Ordem de Serviço não encontrada', 'error')
        return redirect(url_for('index'))
    
    # Check if client is logged in or create account
    cliente_id = None
    if 'user_id' in session:
        cliente_id = session['user_id']
    else:
        # Try to find existing client
        cliente = get_user_by_email(cliente_email)
        if not cliente:
            # Create new client account with a temporary password
            import secrets
            temp_password = secrets.token_urlsafe(8)
            cliente = create_user(cliente_email, temp_password, ordem.cliente_phone, 'cliente', cliente_nome)
            if cliente:
                cliente_id = cliente.id
                # TODO: Send email/SMS with login credentials
        else:
            cliente_id = cliente.id
    
    if cliente_id:
        # Update order status and link client
        update_ordem_status(ordem.id, 'aceito', cliente_id)
        
        # Create escrow transaction (simulated)
        create_transacao(ordem.id, 'escrow', ordem.valor, 'Valor garantido pelo cliente')
        
        flash('Ordem de Serviço aceita! O pagamento foi garantido.', 'success')
        
        # Auto-login client if not logged in
        if 'user_id' not in session:
            session['user_id'] = cliente_id
            session['user_type'] = 'cliente'
            session['user_name'] = cliente_nome
        
        return redirect(url_for('cliente'))
    
    flash('Erro ao processar aceite', 'error')
    return redirect(url_for('visualizar_os', link_id=link_id))

@app.route('/recusar_os', methods=['POST'])
def recusar_os():
    link_id = request.form.get('link_id')
    motivo = request.form.get('motivo', '')
    
    ordem = get_ordem_by_link(link_id)
    if ordem:
        update_ordem_status(ordem.id, 'cancelado')
        create_transacao(ordem.id, 'penalidade', 0, f'Ordem recusada pelo cliente. Motivo: {motivo}')
        flash('Ordem de Serviço recusada', 'info')
    
    return redirect(url_for('index'))

@app.route('/finalizar_servico', methods=['POST'])
def finalizar_servico():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    ordem_id = request.form.get('ordem_id')
    user_id = session['user_id']
    
    # Here we would implement mutual confirmation logic
    # For now, we'll just mark as completed
    update_ordem_status(ordem_id, 'finalizado')
    
    # Calculate and create payment and fee transactions
    ordem = get_ordem_by_id(ordem_id)
    if ordem:
        taxa_transacao = float(get_configuracao('taxa_transacao') or 3.5) / 100
        valor_taxa = ordem.valor * taxa_transacao
        valor_prestador = ordem.valor - valor_taxa
        
        create_transacao(ordem.id, 'pagamento', valor_prestador, 'Pagamento ao prestador')
        create_transacao(ordem.id, 'taxa', valor_taxa, 'Taxa da plataforma')
    
    flash('Serviço finalizado com sucesso!', 'success')
    return redirect(url_for('dashboard'))

# Admin routes
@app.route('/admin')
def admin_dashboard():
    if 'admin_id' not in session:
        return redirect(url_for('admin_login'))
    
    # Get dashboard statistics
    from database import db
    total_users = len(db.fetch_query("SELECT id FROM users"))
    total_orders = len(db.fetch_query("SELECT id FROM ordens_servico"))
    active_orders = len(db.fetch_query("SELECT id FROM ordens_servico WHERE status IN ('aceito', 'garantido')"))
    
    stats = {
        'total_users': total_users,
        'total_orders': total_orders,
        'active_orders': active_orders
    }
    
    return render_template('admin_dashboard.html', stats=stats)

@app.route('/admin/users')
def admin_users():
    if 'admin_id' not in session:
        return redirect(url_for('admin_login'))
    
    users = get_all_users()
    admin_users = get_all_admin_users()
    
    return render_template('admin_users.html', users=users, admin_users=admin_users)

@app.route('/admin/settings', methods=['GET', 'POST'])
def admin_settings():
    if 'admin_id' not in session:
        return redirect(url_for('admin_login'))
    
    if request.method == 'POST':
        # Update configurations
        configs = [
            'taxa_transacao', 'taxa_penalidade_desistencia', 
            'taxa_contestacao', 'carteira_plataforma', 'mensagem_cliente'
        ]
        
        for config in configs:
            value = request.form.get(config)
            if value is not None:
                update_configuracao(config, value)
        
        flash('Configurações atualizadas com sucesso!', 'success')
    
    # Get current configurations
    configs = {}
    config_keys = [
        'taxa_transacao', 'taxa_penalidade_desistencia', 
        'taxa_contestacao', 'carteira_plataforma', 'mensagem_cliente'
    ]
    
    for key in config_keys:
        configs[key] = get_configuracao(key)
    
    return render_template('admin_settings.html', configs=configs)

@app.route('/admin/create_user', methods=['POST'])
def admin_create_user():
    if 'admin_id' not in session:
        return redirect(url_for('admin_login'))
    
    email = request.form.get('email')
    password = request.form.get('password')
    papel = request.form.get('papel')
    
    from database import db
    from werkzeug.security import generate_password_hash
    
    password_hash = generate_password_hash(password)
    
    try:
        db.execute_query("""
            INSERT INTO admin_users (email, password_hash, papel) 
            VALUES (%s, %s, %s)
        """, (email, password_hash, papel))
        
        flash('Usuário administrativo criado com sucesso!', 'success')
    except:
        flash('Erro ao criar usuário', 'error')
    
    return redirect(url_for('admin_users'))

# API endpoints for AJAX requests
@app.route('/api/order_status/<int:order_id>')
def api_order_status(order_id):
    if 'user_id' not in session and 'admin_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    
    from database import get_ordem_by_id
    ordem = get_ordem_by_id(order_id)
    
    if ordem:
        return jsonify({'status': ordem.status})
    
    return jsonify({'error': 'Order not found'}), 404
