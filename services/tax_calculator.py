"""
Tax Calculator - Centraliza todos os cálculos de taxas e penalidades

Este serviço unifica todos os cálculos de taxas do sistema:
- Taxa de transação (serviço)
- Taxa de penalidade por desistência
- Taxa de contestação
- Cálculos de garantias e bloqueios

Elimina código duplicado e garante consistência nos cálculos financeiros.
"""

from typing import Dict, Tuple, NamedTuple
import logging
from models import Configuracao


class TaxRates(NamedTuple):
    """Estrutura que contém todas as taxas do sistema"""
    transaction_rate: float      # Taxa de transação (%)
    penalty_rate: float         # Taxa de penalidade por desistência (%)
    contestation_rate: float    # Taxa de contestação (%)


class TaxCalculation(NamedTuple):
    """Resultado de cálculo de taxas"""
    service_fee: float          # Taxa do serviço
    penalty_fee: float          # Taxa de penalidade
    guarantee_amount: float     # Valor de garantia necessário
    net_amount: float          # Valor líquido para o prestador
    platform_fee: float       # Taxa da plataforma


class TaxCalculator:
    """Calculadora centralizada de taxas e penalidades"""
    
    # Cache para taxas (evita consulta DB repetida)
    _cached_rates: TaxRates = None
    
    @classmethod
    def get_current_rates(cls) -> TaxRates:
        """
        Obtém as taxas atuais do sistema
        
        Returns:
            TaxRates: Estrutura com todas as taxas
        """
        if cls._cached_rates is None:
            cls._refresh_rates()
        return cls._cached_rates
    
    @classmethod
    def _refresh_rates(cls):
        """Atualiza o cache de taxas a partir do banco de dados"""
        try:
            # Taxa de transação (padrão: 3.5%)
            taxa_transacao_config = Configuracao.query.filter_by(chave='taxa_transacao').first()
            transaction_rate = float(taxa_transacao_config.valor) / 100 if taxa_transacao_config else 0.035
            
            # Taxa de penalidade por desistência (padrão: 10%)
            taxa_penalidade_config = Configuracao.query.filter_by(chave='taxa_penalidade_desistencia').first()
            penalty_rate = float(taxa_penalidade_config.valor) / 100 if taxa_penalidade_config else 0.10
            
            # Taxa de contestação (padrão: 15%)
            taxa_contestacao_config = Configuracao.query.filter_by(chave='taxa_contestacao').first()
            contestation_rate = float(taxa_contestacao_config.valor) / 100 if taxa_contestacao_config else 0.15
            
            cls._cached_rates = TaxRates(
                transaction_rate=transaction_rate,
                penalty_rate=penalty_rate,
                contestation_rate=contestation_rate
            )
            
            logging.info(f"TaxCalculator rates refreshed: {cls._cached_rates}")
            
        except Exception as e:
            # Usar valores padrão em caso de erro
            logging.error(f"TaxCalculator._refresh_rates error: {e}. Using defaults.")
            cls._cached_rates = TaxRates(
                transaction_rate=0.035,  # 3.5%
                penalty_rate=0.10,      # 10%
                contestation_rate=0.15  # 15%
            )
    
    @classmethod
    def clear_cache(cls):
        """Limpa o cache de taxas (força recarregamento na próxima consulta)"""
        cls._cached_rates = None
        logging.info("TaxCalculator cache cleared")
    
    @classmethod
    def calculate_service_taxes(cls, service_value: float) -> TaxCalculation:
        """
        Calcula todas as taxas relacionadas a um serviço
        
        Args:
            service_value: Valor do serviço
            
        Returns:
            TaxCalculation: Estrutura com todos os cálculos
        """
        if service_value <= 0:
            logging.warning(f"TaxCalculator.calculate_service_taxes: Valor inválido {service_value}")
            return TaxCalculation(0.0, 0.0, 0.0, service_value, 0.0)
        
        rates = cls.get_current_rates()
        
        # Cálculos básicos
        service_fee = service_value * rates.transaction_rate
        penalty_fee = service_value * rates.penalty_rate
        
        # Garantia = maior valor entre taxa de serviço e penalidade
        guarantee_amount = max(service_fee, penalty_fee)
        
        # Valor líquido para o prestador (após descontar taxa da plataforma)
        net_amount = service_value - service_fee
        
        # Taxa da plataforma = taxa de serviço
        platform_fee = service_fee
        
        result = TaxCalculation(
            service_fee=service_fee,
            penalty_fee=penalty_fee,
            guarantee_amount=guarantee_amount,
            net_amount=net_amount,
            platform_fee=platform_fee
        )
        
        logging.debug(f"TaxCalculator.calculate_service_taxes({service_value}): {result}")
        return result
    
    @classmethod
    def calculate_guarantee_tokens_needed(cls, service_value: float) -> float:
        """
        Calcula tokens de garantia necessários para um prestador
        
        Args:
            service_value: Valor do serviço
            
        Returns:
            float: Quantidade de tokens necessários em garantia
        """
        calculation = cls.calculate_service_taxes(service_value)
        return calculation.guarantee_amount
    
    @classmethod
    def calculate_platform_earnings(cls, service_value: float) -> float:
        """
        Calcula quanto a plataforma ganha com um serviço
        
        Args:
            service_value: Valor do serviço
            
        Returns:
            float: Valor que vai para a plataforma
        """
        calculation = cls.calculate_service_taxes(service_value)
        return calculation.platform_fee
    
    @classmethod
    def calculate_provider_net_amount(cls, service_value: float) -> float:
        """
        Calcula valor líquido que o prestador recebe
        
        Args:
            service_value: Valor do serviço
            
        Returns:
            float: Valor líquido para o prestador
        """
        calculation = cls.calculate_service_taxes(service_value)
        return calculation.net_amount
    
    @classmethod
    def calculate_penalty_amount(cls, service_value: float) -> float:
        """
        Calcula valor da penalidade por desistência
        
        Args:
            service_value: Valor do serviço
            
        Returns:
            float: Valor da penalidade
        """
        rates = cls.get_current_rates()
        return service_value * rates.penalty_rate
    
    @classmethod
    def calculate_contestation_fee(cls, service_value: float) -> float:
        """
        Calcula taxa de contestação
        
        Args:
            service_value: Valor do serviço
            
        Returns:
            float: Taxa de contestação
        """
        rates = cls.get_current_rates()
        return service_value * rates.contestation_rate
    
    @classmethod
    def get_fee_breakdown(cls, service_value: float) -> Dict[str, float]:
        """
        Retorna detalhamento completo de todas as taxas
        
        Args:
            service_value: Valor do serviço
            
        Returns:
            Dict com breakdown completo das taxas
        """
        calculation = cls.calculate_service_taxes(service_value)
        rates = cls.get_current_rates()
        
        return {
            'service_value': service_value,
            'service_fee': calculation.service_fee,
            'service_fee_rate': rates.transaction_rate * 100,
            'penalty_fee': calculation.penalty_fee,
            'penalty_fee_rate': rates.penalty_rate * 100,
            'contestation_fee': cls.calculate_contestation_fee(service_value),
            'contestation_fee_rate': rates.contestation_rate * 100,
            'guarantee_amount': calculation.guarantee_amount,
            'net_amount': calculation.net_amount,
            'platform_earnings': calculation.platform_fee
        }
    
    @classmethod
    def validate_service_value(cls, service_value: float, min_value: float = 1.0, max_value: float = 100000.0) -> Tuple[bool, str]:
        """
        Valida se um valor de serviço está dentro dos limites aceitáveis
        
        Args:
            service_value: Valor a validar
            min_value: Valor mínimo permitido
            max_value: Valor máximo permitido
            
        Returns:
            Tuple[bool, str]: (válido, mensagem_erro)
        """
        if service_value < min_value:
            return False, f"Valor mínimo é R$ {min_value:.2f}"
        
        if service_value > max_value:
            return False, f"Valor máximo é R$ {max_value:.2f}"
        
        return True, ""
    
    @classmethod
    def format_currency(cls, value: float) -> str:
        """
        Formata valor como moeda brasileira
        
        Args:
            value: Valor a formatar
            
        Returns:
            str: Valor formatado como R$ X,XX
        """
        return f"R$ {value:.2f}".replace('.', ',')
    
    @classmethod
    def format_percentage(cls, rate: float) -> str:
        """
        Formata taxa como porcentagem
        
        Args:
            rate: Taxa decimal (0.035 = 3.5%)
            
        Returns:
            str: Taxa formatada como X,X%
        """
        percentage = rate * 100
        return f"{percentage:.1f}%"
    
    @classmethod
    def calculate_client_total_needed(cls, service_value: float) -> Dict[str, float]:
        """
        Calcula o total que o cliente precisa ter para aceitar uma ordem
        
        Inclui:
        - Valor do serviço 
        - Taxa de contestação (garantia contra contestações indevidas)
        
        Args:
            service_value: Valor do serviço
            
        Returns:
            Dict com breakdown completo do que o cliente precisa
        """
        if service_value <= 0:
            return {
                'service_value': 0.0,
                'contestation_fee': 0.0,
                'total_needed': 0.0,
                'contestation_rate': 0.0
            }
        
        rates = cls.get_current_rates()
        contestation_fee = service_value * rates.contestation_rate
        total_needed = service_value + contestation_fee
        
        return {
            'service_value': service_value,
            'contestation_fee': contestation_fee,
            'total_needed': total_needed,
            'contestation_rate': rates.contestation_rate
        }