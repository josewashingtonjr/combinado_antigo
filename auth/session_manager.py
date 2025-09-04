"""
SessionManager - Gerenciamento centralizado de sessões de usuário

Este módulo centraliza toda a lógica de gerenciamento de sessão e papéis de usuário,
eliminando verificações inconsistentes espalhadas pelo código.
"""

from flask import session, g
from models import User
import logging

logger = logging.getLogger(__name__)


class SessionManager:
    """
    Gerenciador centralizado de sessões que elimina verificações manuais inconsistentes.
    
    Resolve problemas identificados:
    - Verificações de session['user_type'] inconsistentes
    - Lógica de usuários dual espalhada 
    - Mistura de preferred_role com user_type
    """
    
    @staticmethod
    def get_current_user():
        """
        Retorna o usuário atual da sessão.
        
        Returns:
            User: Objeto User ou None se não logado
        """
        if 'user_id' not in session:
            return None
            
        # Cache do usuário na request usando g
        if not hasattr(g, 'current_user'):
            try:
                g.current_user = User.query.get(session['user_id'])
            except Exception as e:
                logger.error(f"Erro ao buscar usuário {session.get('user_id')}: {e}")
                return None
                
        return g.current_user
    
    @staticmethod
    def get_current_role():
        """
        Retorna o papel atual do usuário logado.
        
        REGRA COMBINADO: Todos os usuários podem alternar entre cliente/prestador
        Usa preferred_role como fonte única da verdade para TODOS os usuários.
        
        Returns:
            str: 'prestador', 'cliente' ou None
        """
        user = SessionManager.get_current_user()
        if not user:
            return None
            
        # CORREÇÃO: Todos os usuários usam preferred_role (não só dual)
        # Se preferred_role está definido, usa ele. Senão, fallback para user_type
        if hasattr(user, 'preferred_role') and user.preferred_role:
            return user.preferred_role
            
        # Fallback para user_type se preferred_role não está definido
        return user.user_type
    
    @staticmethod
    def can_access_role(required_role):
        """
        Verifica se o usuário atual pode acessar um papel específico.
        
        REGRA COMBINADO: Todo usuário pode ser cliente OU prestador (dual)
        
        Args:
            required_role (str or list): Papel(is) requerido(s)
            
        Returns:
            bool: True se pode acessar
        """
        user = SessionManager.get_current_user()
        if not user:
            return False
            
        # Converte string em lista para padronizar
        if isinstance(required_role, str):
            required_roles = [required_role]
        else:
            required_roles = required_role
            
        current_role = SessionManager.get_current_role()
        
        # Verifica se o papel atual está na lista de permitidos
        if current_role in required_roles:
            return True
            
        # CORREÇÃO: REGRA COMBINADO - Todo usuário pode alternar entre cliente/prestador
        # Remove restrição apenas para user_type='dual'
        if user.user_type in ['cliente', 'prestador', 'dual']:
            # Usuários normais também podem acessar tanto cliente quanto prestador
            allowed_roles = ['cliente', 'prestador']
            for role in required_roles:
                if role in allowed_roles:
                    return True
                    
        return False
    
    @staticmethod
    def is_logged_in():
        """
        Verifica se há usuário logado.
        
        Returns:
            bool: True se há usuário válido na sessão
        """
        return SessionManager.get_current_user() is not None
    
    @staticmethod
    def can_be_cliente():
        """
        Verifica se o usuário pode atuar como cliente.
        
        Returns:
            bool: True se pode ser cliente
        """
        user = SessionManager.get_current_user()
        if not user:
            return False
            
        return user.user_type in ['cliente', 'dual']
    
    @staticmethod
    def can_be_prestador():
        """
        Verifica se o usuário pode atuar como prestador.
        
        Returns:
            bool: True se pode ser prestador
        """
        user = SessionManager.get_current_user()
        if not user:
            return False
            
        return user.user_type in ['prestador', 'dual']
    
    @staticmethod
    def switch_role(new_role):
        """
        Alterna o papel de um usuário dual.
        
        Args:
            new_role (str): Novo papel ('cliente' ou 'prestador')
            
        Returns:
            bool: True se alternância foi bem-sucedida
        """
        user = SessionManager.get_current_user()
        if not user:
            logger.warning(f"Usuário não encontrado para alternar papel")
            return False
            
        if new_role not in ['cliente', 'prestador']:
            logger.warning(f"Papel inválido para alternância: {new_role}")
            return False
            
        try:
            # Atualiza preferred_role no banco (fonte única da verdade)
            from app import db
            user.preferred_role = new_role
            db.session.commit()
            
            # Limpa cache do usuário para forçar reload
            if hasattr(g, 'current_user'):
                delattr(g, 'current_user')
                
            logger.info(f"Usuário {user.id} alternou para papel: {new_role}")
            return True
            
        except Exception as e:
            logger.error(f"Erro ao alternar papel para {new_role}: {e}")
            return False
    
    @staticmethod
    def clear_session():
        """
        Limpa dados da sessão atual.
        """
        session.clear()
        if hasattr(g, 'current_user'):
            delattr(g, 'current_user')
    
    @staticmethod
    def get_session_info():
        """
        Retorna informações da sessão para debug.
        
        Returns:
            dict: Informações da sessão atual
        """
        user = SessionManager.get_current_user()
        return {
            'logged_in': SessionManager.is_logged_in(),
            'user_id': session.get('user_id'),
            'user_type': user.user_type if user else None,
            'current_role': SessionManager.get_current_role(),
            'can_be_cliente': SessionManager.can_be_cliente(),
            'can_be_prestador': SessionManager.can_be_prestador()
        }