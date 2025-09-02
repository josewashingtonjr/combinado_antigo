"""
Rotas para gestão de carteiras digitais
Sistema de visualização e transferências
"""

from flask import render_template, request, redirect, url_for, session, flash, jsonify
from app import app, db
from models import User
from wallet_models import Wallet, WalletTransaction
from escrow_models import EscrowWallet
from services.wallet_service import WalletService
from services.escrow_service import EscrowService
from auth.decorators import require_login, admin_required
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


@app.route('/wallet')
@require_login
def wallet_view():
    """Visualização da carteira do usuário"""
    user = User.query.get(session['user_id'])
    if not user:
        flash('Usuário não encontrado', 'error')
        return redirect(url_for('index'))
    
    # Buscar carteira do usuário
    wallet = None
    if user.wallet_address:
        wallet = Wallet.query.filter_by(wallet_address=user.wallet_address).first()
    else:
        # Tentar criar carteira se não existir
        if user.cpf:
            wallet, msg = user.create_wallet()
            if not wallet:
                flash(f'Erro ao criar carteira: {msg}', 'warning')
    
    # Buscar últimas transações
    transactions = []
    if wallet:
        transactions = WalletTransaction.query.filter(
            (WalletTransaction.from_wallet_id == wallet.id) |
            (WalletTransaction.to_wallet_id == wallet.id)
        ).order_by(WalletTransaction.created_at.desc()).limit(10).all()
    
    return render_template('wallet_view.html',
                         user=user,
                         wallet=wallet,
                         transactions=transactions)


@app.route('/wallet/history')
@require_login
def wallet_history():
    """Histórico completo de transações"""
    user = User.query.get(session['user_id'])
    if not user or not user.wallet_address:
        flash('Carteira não encontrada', 'error')
        return redirect(url_for('wallet_view'))
    
    wallet = Wallet.query.filter_by(wallet_address=user.wallet_address).first()
    if not wallet:
        flash('Carteira não encontrada', 'error')
        return redirect(url_for('wallet_view'))
    
    # Buscar todas as transações
    transactions = WalletTransaction.query.filter(
        (WalletTransaction.from_wallet_id == wallet.id) |
        (WalletTransaction.to_wallet_id == wallet.id)
    ).order_by(WalletTransaction.created_at.desc()).all()
    
    return render_template('wallet_history.html',
                         user=user,
                         wallet=wallet,
                         transactions=transactions)


@app.route('/wallet/transfer', methods=['POST'])
@require_login
def transfer_tokens():
    """Transferir tokens entre carteiras"""
    user = User.query.get(session['user_id'])
    if not user or not user.wallet_address:
        flash('Você precisa ter uma carteira para fazer transferências', 'error')
        return redirect(url_for('wallet_view'))
    
    to_wallet_address = request.form.get('to_wallet')
    amount = request.form.get('amount')
    description = request.form.get('description', '')
    
    try:
        if not amount:
            flash('Valor é obrigatório', 'error')
            return redirect(url_for('wallet_view'))
            
        amount = float(amount)
        if amount <= 0:
            flash('Valor deve ser maior que zero', 'error')
            return redirect(url_for('wallet_view'))
        
        # Buscar carteiras
        from_wallet = Wallet.query.filter_by(wallet_address=user.wallet_address).first()
        to_wallet = Wallet.query.filter_by(wallet_address=to_wallet_address).first()
        
        if not from_wallet or not to_wallet:
            flash('Carteira não encontrada', 'error')
            return redirect(url_for('wallet_view'))
        
        # Realizar transferência
        success, msg = WalletService.transfer(
            from_wallet=from_wallet,
            to_wallet=to_wallet,
            amount=amount,
            description=description or f"Transferência de {user.nome}"
        )
        
        if success:
            flash(f'Transferência de {amount:.2f} TC realizada com sucesso!', 'success')
        else:
            flash(f'Erro na transferência: {msg}', 'error')
            
    except ValueError:
        flash('Valor inválido', 'error')
    except Exception as e:
        logger.error(f"Erro na transferência: {e}")
        flash('Erro ao processar transferência', 'error')
    
    return redirect(url_for('wallet_view'))


@app.route('/wallet/buy', methods=['POST'])
@require_login
def wallet_buy_tokens():
    """Comprar tokens (simula pagamento)"""
    user = User.query.get(session['user_id'])
    if not user:
        flash('Usuário não encontrado', 'error')
        return redirect(url_for('wallet_view'))
    
    # Garantir que tem carteira
    if not user.wallet_address:
        if user.cpf:
            wallet, msg = user.create_wallet()
            if not wallet:
                flash(f'Erro ao criar carteira: {msg}', 'error')
                return redirect(url_for('wallet_view'))
        else:
            flash('CPF necessário para criar carteira', 'error')
            return redirect(url_for('wallet_view'))
    
    amount = request.form.get('amount')
    payment_method = request.form.get('payment_method')
    
    try:
        if not amount:
            flash('Valor é obrigatório', 'error')
            return redirect(url_for('wallet_view'))
            
        amount = float(amount)
        if amount < 10:
            flash('Valor mínimo de compra: 10 TC', 'error')
            return redirect(url_for('wallet_view'))
        
        # Buscar carteira admin
        admin_wallet = WalletService.get_admin_wallet()
        if not admin_wallet:
            flash('Sistema temporariamente indisponível', 'error')
            return redirect(url_for('wallet_view'))
        
        # Buscar carteira do usuário
        user_wallet = Wallet.query.filter_by(wallet_address=user.wallet_address).first()
        if not user_wallet:
            flash('Carteira do usuário não encontrada', 'error')
            return redirect(url_for('wallet_view'))
        
        # Simular pagamento aprovado e transferir tokens
        success, msg = WalletService.transfer(
            from_wallet=admin_wallet,
            to_wallet=user_wallet,
            amount=amount,
            description=f"Compra de tokens via {payment_method}"
        )
        
        if success:
            flash(f'Compra de {amount:.2f} TC realizada com sucesso!', 'success')
            # Aqui entraria integração com gateway de pagamento real
        else:
            flash(f'Erro na compra: {msg}', 'error')
            
    except ValueError:
        flash('Valor inválido', 'error')
    except Exception as e:
        logger.error(f"Erro na compra de tokens: {e}")
        flash('Erro ao processar compra', 'error')
    
    return redirect(url_for('wallet_view'))


@app.route('/admin/wallets')
@admin_required
def admin_wallets():
    """Dashboard de carteiras para admin"""
    # Buscar todas as carteiras
    wallets = Wallet.query.order_by(Wallet.created_at.desc()).all()
    
    # Estatísticas
    total_wallets = len(wallets)
    total_balance = sum(w.get_total_balance() for w in wallets)
    total_locked = sum(w.balance_locked for w in wallets)
    
    # Buscar carteiras de escrow ativas (CORRIGIDO)
    from escrow_models import EscrowWallet, EscrowStatus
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


@app.route('/admin/wallet/<wallet_address>')
@admin_required
def admin_wallet_detail(wallet_address):
    """Detalhes de uma carteira específica"""
    wallet = Wallet.query.filter_by(wallet_address=wallet_address).first()
    if not wallet:
        flash('Carteira não encontrada', 'error')
        return redirect(url_for('admin_wallets'))
    
    # Buscar proprietário
    owner = None
    if wallet.owner_id:
        owner = User.query.get(wallet.owner_id)
    
    # Buscar transações
    transactions = WalletTransaction.query.filter(
        (WalletTransaction.from_wallet_id == wallet.id) |
        (WalletTransaction.to_wallet_id == wallet.id)
    ).order_by(WalletTransaction.created_at.desc()).limit(50).all()
    
    return render_template('admin/wallet_detail.html',
                         wallet=wallet,
                         owner=owner,
                         transactions=transactions)


@app.route('/admin/mint', methods=['POST'])
@admin_required
def admin_mint_tokens():
    """Criar novos tokens (apenas admin)"""
    amount = request.form.get('amount')
    reason = request.form.get('reason')
    
    try:
        if not amount:
            flash('Valor é obrigatório', 'error')
            return redirect(url_for('wallet_view'))
            
        amount = float(amount)
        if amount <= 0:
            flash('Valor deve ser maior que zero', 'error')
            return redirect(url_for('wallet_view'))
        
        # Buscar carteira admin
        admin_wallet = WalletService.get_admin_wallet()
        if not admin_wallet:
            flash('Carteira administrativa não encontrada', 'error')
            return redirect(url_for('wallet_view'))
        
        # Criar tokens
        success, msg = WalletService.mint_tokens(
            admin_wallet,
            amount,
            reason or f"Emissão administrativa - {datetime.now()}"
        )
        
        if success:
            flash(f'{amount:.2f} TC criados com sucesso!', 'success')
            logger.info(f"Admin criou {amount} tokens: {reason}")
        else:
            flash(f'Erro ao criar tokens: {msg}', 'error')
            
    except ValueError:
        flash('Valor inválido', 'error')
    except Exception as e:
        logger.error(f"Erro ao criar tokens: {e}")
        flash('Erro ao processar criação de tokens', 'error')
    
    return redirect(url_for('wallet_view'))


@app.route('/admin/escrow')
@admin_required
def admin_escrow_management():
    """Gestão de carteiras de escrow"""
    # Buscar todos os escrows
    all_escrows = EscrowWallet.query.order_by(EscrowWallet.created_at.desc()).all()
    
    # Separar por status
    active = [e for e in all_escrows if e.status.value == 'ATIVA']
    contested = [e for e in all_escrows if e.status.value == 'CONTESTADA']
    released = [e for e in all_escrows if e.status.value == 'LIBERADA']
    reverted = [e for e in all_escrows if e.status.value == 'REVERTIDA']
    
    return render_template('admin/escrow_management.html',
                         active_escrows=active,
                         contested_escrows=contested,
                         released_escrows=released,
                         reverted_escrows=reverted,
                         total_escrows=len(all_escrows))


@app.route('/admin/escrow/<int:escrow_id>/release', methods=['POST'])
@admin_required
def admin_release_escrow(escrow_id):
    """Liberar fundos de escrow"""
    escrow = EscrowWallet.query.get(escrow_id)
    if not escrow:
        flash('Escrow não encontrado', 'error')
        return redirect(url_for('admin_escrow_management'))
    
    to_wallet = request.form.get('to_wallet')
    reason = request.form.get('reason')
    admin_id = session.get('admin_id')
    
    success, msg = EscrowService.release_escrow(escrow, to_wallet, admin_id, reason or 'Liberação administrativa')
    
    if success:
        flash(f'Escrow liberado: {msg}', 'success')
    else:
        flash(f'Erro: {msg}', 'error')
    
    return redirect(url_for('admin_escrow_management'))


@app.route('/admin/escrow/<int:escrow_id>/revert', methods=['POST'])
@admin_required
def admin_revert_escrow(escrow_id):
    """Reverter fundos de escrow"""
    escrow = EscrowWallet.query.get(escrow_id)
    if not escrow:
        flash('Escrow não encontrado', 'error')
        return redirect(url_for('admin_escrow_management'))
    
    reason = request.form.get('reason')
    admin_id = session.get('admin_id')
    
    success, msg = EscrowService.revert_escrow(escrow, admin_id, reason or 'Reversão administrativa')
    
    if success:
        flash(f'Escrow revertido: {msg}', 'success')
    else:
        flash(f'Erro: {msg}', 'error')
    
    return redirect(url_for('admin_escrow_management'))