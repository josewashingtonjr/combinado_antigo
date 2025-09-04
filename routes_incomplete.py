from app import app, db
from flask import render_template, request, redirect, url_for, flash, session, jsonify
from models import User, OrdemServico, Transacao, ConvitePrestador, Configuracao
from services.wallet_service import WalletService
from datetime import datetime, timedelta
from functools import wraps
import logging
import os

# Setup logging
logging.basicConfig(level=logging.DEBUG)

# Decorador para requer login
def require_login(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Por favor, faça login primeiro', 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# SessionManager
class SessionManager:
    @staticmethod
    def get_current_user():
        if 'user_id' in session:
            return User.query.get(session['user_id'])
        return None

# Decorador para requer prestador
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
            flash('Login realizado com sucesso!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Email ou senha inválidos', 'error')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logout realizado com sucesso!', 'success')
    return redirect(url_for('index'))

@app.route('/dashboard')
@require_login
def dashboard():
    user = SessionManager.get_current_user()
    if user.user_type == 'prestador':
        return redirect(url_for('prestador'))
    elif user.user_type == 'cliente':
        return redirect(url_for('cliente'))
    return render_template('dashboard.html', user=user)

@app.route('/prestador')
@require_prestador
def prestador():
    user = SessionManager.get_current_user()
    user_id = user.id
    
    orders = OrdemServico.query.filter_by(prestador_id=user_id).order_by(OrdemServico.created_at.desc()).all()
    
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
    
    # Get wallet transactions
    from wallet_models import WalletTransaction
    wallet = WalletService.get_user_wallet(user.id)
    token_transactions = []
    if wallet:
        token_transactions = WalletTransaction.query.filter(
            (WalletTransaction.from_wallet_id == wallet.id) | 
            (WalletTransaction.to_wallet_id == wallet.id)
        ).order_by(WalletTransaction.created_at.desc()).limit(20).all()
    
    return render_template('prestador.html', orders=orders, user=user, financial_data=financial_data, 
                         saldo_tokens=saldo_tokens, saldo_garantia=saldo_garantia, total_tokens=total_tokens,
                         token_transactions=token_transactions, convites_aceitos=convites_aceitos)

@app.route('/cliente')
@require_login
def cliente():
    user = SessionManager.get_current_user()
    orders = OrdemServico.query.filter_by(cliente_id=user.id).order_by(OrdemServico.created_at.desc()).all()
    return render_template('cliente.html', orders=orders, user=user)

# Arquivo básico mas funcional para restaurar o sistema
