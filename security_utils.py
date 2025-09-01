import re
import secrets
import hashlib
import hmac
import os
import time
from functools import wraps
from flask import session, request, abort, flash, redirect, url_for
import logging

class SecurityManager:
    def __init__(self):
        self.secret_key = os.environ.get('SECRET_KEY', 'dev-key-change-in-production')
        
    def generate_csrf_token(self):
        """Generate CSRF token for forms"""
        if 'csrf_token' not in session:
            session['csrf_token'] = secrets.token_hex(16)
        return session['csrf_token']
    
    def validate_csrf_token(self, token):
        """Validate CSRF token"""
        return token and session.get('csrf_token') == token
    
    def generate_secure_link_id(self):
        """Generate secure unique ID for order links"""
        return secrets.token_urlsafe(32)
    
    def sanitize_input(self, input_data):
        """Sanitize user input to prevent XSS"""
        if isinstance(input_data, str):
            # Remove potentially dangerous characters
            input_data = re.sub(r'[<>"\']', '', input_data)
            # Limit length
            input_data = input_data[:1000]
        return input_data
    
    def validate_email(self, email):
        """Validate email format"""
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        return re.match(pattern, email) is not None
    
    def validate_phone(self, phone):
        """Validate Brazilian phone format"""
        # Remove all non-digits
        digits = re.sub(r'\D', '', phone)
        # Should have 10 or 11 digits
        return len(digits) in [10, 11]
    
    def validate_currency(self, value):
        """Validate currency value"""
        try:
            float_value = float(value)
            return 0 < float_value <= 100000  # Max R$ 100,000
        except (ValueError, TypeError):
            return False
    
    def hash_data(self, data):
        """Create hash of sensitive data"""
        return hashlib.sha256(data.encode()).hexdigest()
    
    def verify_rate_limit(self, identifier, max_attempts=5, window_minutes=15):
        """Simple rate limiting (in production, use Redis or similar)"""
        # This is a basic implementation - in production use proper rate limiting
        current_time = int(time.time())
        window_start = current_time - (window_minutes * 60)
        
        # In a real implementation, you'd store this in a database or cache
        # For now, we'll use session storage for demo purposes
        attempts_key = f"rate_limit_{identifier}"
        
        if attempts_key not in session:
            session[attempts_key] = []
        
        # Clean old attempts
        session[attempts_key] = [attempt for attempt in session[attempts_key] if attempt > window_start]
        
        # Check if limit exceeded
        if len(session[attempts_key]) >= max_attempts:
            return False
        
        # Record this attempt
        session[attempts_key].append(current_time)
        return True
    
    def log_security_event(self, event_type, details, user_id=None):
        """Log security-related events"""
        logging.warning(f"SECURITY EVENT: {event_type} - User: {user_id} - IP: {request.remote_addr} - Details: {details}")

# Security decorators
def require_login(f):
    """Decorator to require user login"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Você precisa fazer login para acessar esta página.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def require_admin(f):
    """Decorator to require admin login"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'admin_id' not in session:
            flash('Acesso negado. Login administrativo necessário.', 'danger')
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated_function

def require_prestador(f):
    """Decorator to require prestador role - DEPRECATED: Use @require_role(['prestador']) instead"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Import aqui para evitar circular imports
        from auth.session_manager import SessionManager
        
        if not SessionManager.is_logged_in():
            flash('Você precisa fazer login para acessar esta página.', 'warning')
            return redirect(url_for('login'))
            
        if not SessionManager.can_access_role('prestador'):
            flash('Para acessar esta área, você precisa alternar para o papel de prestador', 'warning')
            return redirect(url_for('dashboard'))
            
        return f(*args, **kwargs)
    return decorated_function

def require_cliente(f):
    """Decorator to require cliente role - DEPRECATED: Use @require_role(['cliente']) instead"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Import aqui para evitar circular imports
        from auth.session_manager import SessionManager
        
        if not SessionManager.is_logged_in():
            flash('Você precisa fazer login para acessar esta página.', 'warning')
            return redirect(url_for('login'))
            
        if not SessionManager.can_access_role('cliente'):
            flash('Para acessar esta área, você precisa alternar para o papel de cliente', 'warning')
            return redirect(url_for('dashboard'))
            
        return f(*args, **kwargs)
    return decorated_function

def validate_form_data(f):
    """Decorator to validate and sanitize form data"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if request.method == 'POST':
            security_manager = SecurityManager()
            
            # Validate CSRF token (would be implemented with proper CSRF protection)
            # csrf_token = request.form.get('csrf_token')
            # if not security_manager.validate_csrf_token(csrf_token):
            #     abort(403)
            
            # Rate limiting
            user_id = session.get('user_id', request.remote_addr)
            if not security_manager.verify_rate_limit(user_id):
                flash('Muitas tentativas. Tente novamente em alguns minutos.', 'danger')
                return redirect(request.url)
            
            # Sanitize form data
            sanitized_form = {}
            for key, value in request.form.items():
                sanitized_form[key] = security_manager.sanitize_input(value)
            
            # Replace request.form with sanitized data
            request.form = sanitized_form
            
        return f(*args, **kwargs)
    return decorated_function

# Input validation functions
class InputValidator:
    @staticmethod
    def validate_order_data(data):
        """Validate order creation data"""
        errors = []
        
        if not data.get('descricao') or len(data['descricao'].strip()) < 10:
            errors.append('Descrição deve ter pelo menos 10 caracteres.')
        
        if not data.get('valor'):
            errors.append('Valor é obrigatório.')
        else:
            try:
                valor = float(data['valor'])
                if valor <= 0 or valor > 100000:
                    errors.append('Valor deve estar entre R$ 0,01 e R$ 100.000,00.')
            except ValueError:
                errors.append('Valor inválido.')
        
        if not data.get('cliente_phone'):
            errors.append('Telefone do cliente é obrigatório.')
        else:
            security_manager = SecurityManager()
            if not security_manager.validate_phone(data['cliente_phone']):
                errors.append('Telefone inválido.')
        
        if not data.get('data_agendada'):
            errors.append('Data agendada é obrigatória.')
        
        if not data.get('plataforma_envio') or data['plataforma_envio'] not in ['whatsapp', 'telegram']:
            errors.append('Plataforma de envio inválida.')
        
        return errors
    
    @staticmethod
    def validate_user_data(data):
        """Validate user registration data"""
        errors = []
        security_manager = SecurityManager()
        
        if not data.get('nome') or len(data['nome'].strip()) < 2:
            errors.append('Nome deve ter pelo menos 2 caracteres.')
        
        if not data.get('email'):
            errors.append('Email é obrigatório.')
        elif not security_manager.validate_email(data['email']):
            errors.append('Email inválido.')
        
        if not data.get('password') or len(data['password']) < 6:
            errors.append('Senha deve ter pelo menos 6 caracteres.')
        
        if data.get('phone') and not security_manager.validate_phone(data['phone']):
            errors.append('Telefone inválido.')
        
        if data.get('user_type') not in ['cliente', 'prestador']:
            errors.append('Tipo de usuário inválido.')
        
        return errors

# Initialize security manager
security_manager = SecurityManager()

# Additional security headers middleware
def add_security_headers(response):
    """Add security headers to responses"""
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com; style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com; font-src 'self' https://cdnjs.cloudflare.com; img-src 'self' data: https:;"
    return response