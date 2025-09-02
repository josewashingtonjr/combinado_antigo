"""
Decoradores de Autorização - Sistema unificado de controle de acesso

Este módulo implementa decoradores que substituem verificações manuais inconsistentes
de sessão espalhadas pelo código, usando o SessionManager centralizado.
"""

from functools import wraps
from flask import redirect, url_for, flash, request
from auth.session_manager import SessionManager
import logging

logger = logging.getLogger(__name__)


def require_login(f):
    """
    Decorador que exige usuário logado.
    
    Substitui verificações manuais de 'user_id' in session.
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not SessionManager.is_logged_in():
            flash('Você precisa estar logado para acessar esta página', 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function


def require_role(required_roles):
    """
    Decorador que exige papel(is) específico(s).
    
    Args:
        required_roles (str or list): Papel(is) requerido(s)
        
    Exemplos:
        @require_role('cliente')
        @require_role(['cliente', 'prestador'])
        @require_role('prestador')
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # Primeiro verifica se está logado
            if not SessionManager.is_logged_in():
                flash('Você precisa estar logado para acessar esta página', 'error')
                return redirect(url_for('login'))
            
            # Verifica se tem o papel necessário
            if not SessionManager.can_access_role(required_roles):
                user = SessionManager.get_current_user()
                current_role = SessionManager.get_current_role()
                
                # Log para debug
                logger.warning(f"Acesso negado: usuário {user.id if user else 'None'} (tipo: {user.user_type if user else 'None'}, papel atual: {current_role}) tentou acessar {required_roles}")
                
                # Mensagem específica baseada no tipo de usuário
                if user and user.user_type == 'dual':
                    # Usuário dual pode alternar papéis
                    if isinstance(required_roles, str):
                        required_role = required_roles
                    else:
                        required_role = required_roles[0]  # Pega o primeiro papel
                        
                    flash(f'Para acessar esta área, você precisa alternar para o papel de {required_role}', 'warning')
                    return redirect(url_for('dashboard'))
                else:
                    # Usuário não tem permissão
                    if isinstance(required_roles, str):
                        required_text = required_roles
                    else:
                        required_text = ' ou '.join(required_roles)
                        
                    flash(f'Você não tem permissão para acessar esta área. Papel necessário: {required_text}', 'error')
                    return redirect(url_for('dashboard'))
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def require_cliente(f):
    """
    Decorador de conveniência para exigir papel de cliente.
    
    Equivale a @require_role('cliente') + proteção anti-admin
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        from flask import session
        
        # PROTEÇÃO: Impedir que administradores acessem dashboards de usuário
        if 'admin_id' in session:
            flash('Administradores não podem acessar dashboards de usuários. Use o painel administrativo.', 'warning')
            return redirect(url_for('admin_dashboard'))
        
        # PROTEÇÃO ADICIONAL: Verificar se usuário logado é admin
        user = SessionManager.get_current_user()
        if user and hasattr(user, 'user_type') and user.user_type == 'admin':
            flash('Contas administrativas devem usar o painel administrativo. Redirecionando...', 'warning')
            return redirect(url_for('admin_dashboard'))
        
        # Aplicar validação normal de cliente
        return require_role('cliente')(f)(*args, **kwargs)
    return decorated_function


def require_prestador(f):
    """
    Decorador de conveniência para exigir papel de prestador.
    
    Equivale a @require_role('prestador') + proteção anti-admin
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        from flask import session
        
        # PROTEÇÃO: Impedir que administradores acessem dashboards de usuário
        if 'admin_id' in session:
            flash('Administradores não podem acessar dashboards de usuários. Use o painel administrativo.', 'warning')
            return redirect(url_for('admin_dashboard'))
        
        # PROTEÇÃO ADICIONAL: Verificar se usuário logado é admin
        user = SessionManager.get_current_user()
        if user and hasattr(user, 'user_type') and user.user_type == 'admin':
            flash('Contas administrativas devem usar o painel administrativo. Redirecionando...', 'warning')
            return redirect(url_for('admin_dashboard'))
        
        # Aplicar validação normal de prestador
        return require_role('prestador')(f)(*args, **kwargs)
    return decorated_function


def require_dual_user(f):
    """
    Decorador de conveniência para exigir qualquer papel (cliente ou prestador).
    
    Equivale a @require_role(['cliente', 'prestador']) + proteção anti-admin
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        from flask import session
        
        # PROTEÇÃO: Impedir que administradores acessem dashboards de usuário
        if 'admin_id' in session:
            flash('Administradores não podem acessar dashboards de usuários. Use o painel administrativo.', 'warning')
            return redirect(url_for('admin_dashboard'))
        
        # PROTEÇÃO ADICIONAL: Verificar se usuário logado é admin
        user = SessionManager.get_current_user()
        if user and hasattr(user, 'user_type') and user.user_type == 'admin':
            flash('Contas administrativas devem usar o painel administrativo. Redirecionando...', 'warning')
            return redirect(url_for('admin_dashboard'))
        
        # Aplicar validação normal de usuário dual
        return require_role(['cliente', 'prestador'])(f)(*args, **kwargs)
    return decorated_function


def admin_required(f):
    """
    Decorador para áreas administrativas.
    
    Verifica se é usuário admin logado.
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Verifica sessão de admin (mantém lógica existente)
        from flask import session
        if 'admin_id' not in session:
            flash('Acesso restrito - Login administrativo necessário', 'error')
            return redirect(url_for('admin_login'))
        
        return f(*args, **kwargs)
    return decorated_function


def log_access_attempt(f):
    """
    Decorador para logar tentativas de acesso (útil para auditoria).
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        user = SessionManager.get_current_user()
        if user:
            logger.info(f"Acesso à {f.__name__}: usuário {user.id} ({SessionManager.get_current_role()})")
        else:
            logger.info(f"Acesso à {f.__name__}: usuário não logado")
        
        return f(*args, **kwargs)
    return decorated_function


# Funções auxiliares para templates

def get_user_navigation_context():
    """
    Retorna contexto de navegação para templates.
    
    Substitui verificações manuais nos templates.
    
    Returns:
        dict: Contexto com permissões do usuário
    """
    return {
        'is_logged_in': SessionManager.is_logged_in(),
        'current_user': SessionManager.get_current_user(),
        'current_role': SessionManager.get_current_role(),
        'can_be_cliente': SessionManager.can_be_cliente(),
        'can_be_prestador': SessionManager.can_be_prestador(),
        'session_info': SessionManager.get_session_info()
    }