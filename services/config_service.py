"""
ConfigService - Serviço centralizado para gerenciamento de configurações
RF008: Centraliza toda lógica de configuração em um único ponto
"""

from decimal import Decimal
import logging
from typing import Dict, Any, Optional
from app import db


class ConfigService:
    """Serviço centralizado para configurações do sistema"""
    
    # Cache de configurações para performance
    _config_cache: Dict[str, Any] = {}
    
    @staticmethod
    def get_config(key: str, default_value: str = "") -> str:
        """
        Obtém valor de configuração do sistema
        
        Args:
            key: Chave da configuração
            default_value: Valor padrão se não encontrado
            
        Returns:
            Valor da configuração como string
        """
        try:
            # Verificar cache primeiro
            if key in ConfigService._config_cache:
                return ConfigService._config_cache[key]
                
            # Importar aqui para evitar importação circular
            from models import Configuracao
            
            config = Configuracao.query.filter_by(chave=key).first()
            value = config.valor if config else default_value
            
            # Armazenar no cache
            ConfigService._config_cache[key] = value
            return value
            
        except Exception as e:
            logging.error(f"Erro ao buscar configuração {key}: {e}")
            return default_value
    
    @staticmethod
    def get_float_config(key: str, default_value: float = 0.0) -> float:
        """
        Obtém configuração como float
        
        Args:
            key: Chave da configuração
            default_value: Valor padrão
            
        Returns:
            Valor como float
        """
        try:
            value_str = ConfigService.get_config(key, str(default_value))
            return float(value_str)
        except (ValueError, TypeError):
            logging.error(f"Erro ao converter configuração {key} para float")
            return default_value
    
    @staticmethod
    def get_percentage_config(key: str, default_percentage: float = 0.0) -> float:
        """
        Obtém configuração como percentual (divide por 100)
        
        Args:
            key: Chave da configuração
            default_percentage: Valor padrão já em formato decimal (ex: 0.05 para 5%)
            
        Returns:
            Valor como percentual decimal
        """
        try:
            value_str = ConfigService.get_config(key, str(default_percentage * 100))
            percentage = float(value_str) / 100
            return percentage
        except (ValueError, TypeError):
            logging.error(f"Erro ao converter configuração {key} para percentual")
            return default_percentage
    
    @staticmethod
    def get_decimal_config(key: str, default_value: Decimal = Decimal('0')) -> Decimal:
        """
        Obtém configuração como Decimal para cálculos precisos
        
        Args:
            key: Chave da configuração
            default_value: Valor padrão
            
        Returns:
            Valor como Decimal
        """
        try:
            value_str = ConfigService.get_config(key, str(default_value))
            return Decimal(str(value_str))
        except (ValueError, TypeError):
            logging.error(f"Erro ao converter configuração {key} para Decimal")
            return default_value
    
    @staticmethod 
    def get_tax_rates() -> Dict[str, float]:
        """
        Obtém todas as taxas do sistema de forma centralizada (RF008)
        
        Returns:
            Dicionário com todas as taxas em formato decimal
        """
        return {
            'transaction_rate': ConfigService.get_percentage_config('taxa_transacao', 0.035),    # 3.5% default
            'penalty_rate': ConfigService.get_percentage_config('taxa_penalidade_desistencia', 0.10),    # 10% default
            'contestation_rate': ConfigService.get_percentage_config('taxa_contestacao', 0.15),  # 15% default
            'guarantee_rate': ConfigService.get_percentage_config('taxa_garantia_bloqueio', 0.15), # 15% default
            'platform_rate': ConfigService.get_percentage_config('taxa_plataforma', 0.05)        # 5% default
        }
    
    @staticmethod
    def get_messaging_config() -> Dict[str, str]:
        """
        Obtém configurações de mensageria (WhatsApp, Telegram)
        
        Returns:
            Dicionário com configurações de mensageria
        """
        return {
            'whatsapp_phone_id': ConfigService.get_config('whatsapp_phone_id'),
            'whatsapp_access_token': ConfigService.get_config('whatsapp_access_token'),
            'whatsapp_webhook_token': ConfigService.get_config('whatsapp_webhook_token'),
            'whatsapp_business_id': ConfigService.get_config('whatsapp_business_id'),
            'telegram_bot_token': ConfigService.get_config('telegram_bot_token'),
            'telegram_webhook_url': ConfigService.get_config('telegram_webhook_url'),
            'telegram_bot_username': ConfigService.get_config('telegram_bot_username')
        }
    
    @staticmethod
    def get_blockchain_config() -> Dict[str, str]:
        """
        Obtém configurações de blockchain
        
        Returns:
            Dicionário com configurações de blockchain
        """
        return {
            'blockchain_network': ConfigService.get_config('blockchain_network'),
            'blockchain_rpc_url': ConfigService.get_config('blockchain_rpc_url'),
            'smart_contract_address': ConfigService.get_config('smart_contract_address'),
            'wallet_private_key': ConfigService.get_config('wallet_private_key')
        }
    
    @staticmethod
    def get_payment_config() -> Dict[str, str]:
        """
        Obtém configurações de pagamento
        
        Returns:
            Dicionário com configurações de pagamento
        """
        return {
            'payment_provider': ConfigService.get_config('payment_provider'),
            'payment_public_key': ConfigService.get_config('payment_public_key'),
            'payment_secret_key': ConfigService.get_config('payment_secret_key'),
            'payment_webhook_secret': ConfigService.get_config('payment_webhook_secret'),
            'payment_mode': ConfigService.get_config('payment_mode')
        }
    
    @staticmethod
    def set_config(key: str, value: str) -> bool:
        """
        Define valor de configuração
        
        Args:
            key: Chave da configuração
            value: Novo valor
            
        Returns:
            True se sucesso, False se erro
        """
        try:
            from models import Configuracao
            
            config = Configuracao.query.filter_by(chave=key).first()
            if config:
                config.valor = value
            else:
                config = Configuracao(chave=key, valor=value)
                db.session.add(config)
                
            db.session.commit()
            
            # Atualizar cache
            ConfigService._config_cache[key] = value
            
            logging.info(f"Configuração {key} atualizada para: {value}")
            return True
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"Erro ao definir configuração {key}: {e}")
            return False
    
    @staticmethod
    def clear_cache():
        """Limpa cache de configurações"""
        ConfigService._config_cache.clear()
        logging.info("Cache de configurações limpo")
    
    @staticmethod
    def get_all_configs() -> Dict[str, str]:
        """
        Obtém todas as configurações do sistema
        
        Returns:
            Dicionário com todas as configurações
        """
        try:
            from models import Configuracao
            
            configs = {}
            all_configs = Configuracao.query.all()
            
            for config in all_configs:
                configs[config.chave] = config.valor
                # Atualizar cache
                ConfigService._config_cache[config.chave] = config.valor
                
            return configs
            
        except Exception as e:
            logging.error(f"Erro ao buscar todas as configurações: {e}")
            return {}