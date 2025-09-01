"""
Token Service - Centraliza todas as operações financeiras com tokens

Este serviço encapsula toda a lógica de manipulação de tokens, garantindo:
- Consistência nas operações financeiras
- Logging automático de todas as transações
- Validações centralizadas
- Facilidade de manutenção e extensão
"""

from decimal import Decimal
from typing import Optional, Tuple
import logging
import uuid
from app import db
from models import User, CarteiraToken, TransacaoToken, AdminUser


class TokenService:
    """Serviço centralizado para todas as operações com tokens"""
    
    @staticmethod
    def validate_token_creation(quantidade: float, tipo: str, user_id: int, 
                               origem_user_id: Optional[int] = None, 
                               admin_id: Optional[int] = None) -> Tuple[bool, str]:
        """
        Valida se a criação de tokens é válida e não está criando tokens "do nada"
        
        Args:
            quantidade: Quantidade de tokens
            tipo: Tipo de transação ('credito', 'debito', etc.)
            user_id: ID do usuário recebendo/perdendo tokens
            origem_user_id: ID do usuário de origem (para transferências)
            admin_id: ID do admin (para criação administrativa)
            
        Returns:
            Tuple[bool, str]: (é_válido, mensagem_erro)
        """
        # Tokens de crédito devem ter origem válida
        if tipo == 'credito':
            # Crédito por admin (criação válida de tokens)
            if admin_id:
                admin = AdminUser.query.get(admin_id)
                if admin and admin.papel == 'admin':
                    return True, ""
                else:
                    return False, "Admin inválido para criação de tokens"
            
            # Crédito por transferência
            if origem_user_id:
                origem_user = User.query.get(origem_user_id)
                if origem_user:
                    # Verificar se o usuário de origem tem saldo suficiente
                    if TokenService.has_sufficient_balance(origem_user_id, quantidade):
                        return True, ""
                    else:
                        return False, f"Usuário origem {origem_user_id} não tem saldo suficiente"
                else:
                    return False, f"Usuário origem {origem_user_id} não encontrado"
            
            # Crédito sem origem identificada (suspeito)
            return False, "Crédito de tokens deve ter origem válida (admin ou transferência)"
        
        # Outros tipos de transação (débito, etc.) são normalmente válidos
        return True, ""
    
    @staticmethod
    def get_balance(user_id: int) -> float:
        """
        Obtém o saldo disponível de tokens do usuário
        
        Args:
            user_id: ID do usuário
            
        Returns:
            float: Saldo disponível de tokens
        """
        carteira = CarteiraToken.query.filter_by(user_id=user_id).first()
        return float(carteira.saldo) if carteira else 0.0
    
    @staticmethod
    def get_guaranteed_balance(user_id: int) -> float:
        """
        Obtém o saldo bloqueado em garantia do usuário
        
        Args:
            user_id: ID do usuário
            
        Returns:
            float: Saldo bloqueado em garantia
        """
        carteira = CarteiraToken.query.filter_by(user_id=user_id).first()
        return float(carteira.saldo_garantia) if carteira else 0.0
    
    @staticmethod
    def get_total_balance(user_id: int) -> float:
        """
        Obtém o saldo total (disponível + garantia) do usuário
        
        Args:
            user_id: ID do usuário
            
        Returns:
            float: Saldo total de tokens
        """
        carteira = CarteiraToken.query.filter_by(user_id=user_id).first()
        if not carteira:
            return 0.0
        return float(carteira.saldo + carteira.saldo_garantia)
    
    @staticmethod
    def has_sufficient_balance(user_id: int, quantidade: float) -> bool:
        """
        Verifica se o usuário tem saldo suficiente disponível
        
        Args:
            user_id: ID do usuário
            quantidade: Quantidade de tokens necessária
            
        Returns:
            bool: True se tem saldo suficiente
        """
        return TokenService.get_balance(user_id) >= quantidade
    
    @staticmethod
    def add_tokens(user_id: int, quantidade: float, descricao: str = "", 
                   ordem_id: Optional[int] = None, origem_user_id: Optional[int] = None,
                   admin_id: Optional[int] = None) -> Tuple[bool, float]:
        """
        Adiciona tokens à carteira do usuário com validação de origem
        
        Args:
            user_id: ID do usuário
            quantidade: Quantidade de tokens a adicionar
            descricao: Descrição da transação
            ordem_id: ID da ordem relacionada (opcional)
            origem_user_id: ID do usuário de origem (para transferências)
            admin_id: ID do admin (para criação administrativa)
            
        Returns:
            Tuple[bool, float]: (sucesso, novo_saldo)
        """
        try:
            # Validações básicas
            if quantidade <= 0:
                logging.error(f"TokenService.add_tokens: Quantidade inválida {quantidade}")
                return False, 0.0
            
            # Validar origem dos tokens
            valido, erro = TokenService.validate_token_creation(
                quantidade, 'credito', user_id, origem_user_id, admin_id
            )
            if not valido:
                logging.error(f"TokenService.add_tokens: Validação falhou - {erro}")
                return False, 0.0
            
            # Obter ou criar carteira
            carteira = CarteiraToken.query.filter_by(user_id=user_id).first()
            if not carteira:
                carteira = CarteiraToken()
                carteira.user_id = user_id
                carteira.saldo = Decimal('0.0')
                carteira.saldo_garantia = Decimal('0.0')
                db.session.add(carteira)
            
            # Adicionar tokens
            carteira.saldo += Decimal(str(quantidade))
            
            # Log da transação com código único e rastreamento
            transacao = TransacaoToken()
            transacao.user_id = user_id
            transacao.tipo = 'credito'
            transacao.quantidade = quantidade
            transacao.descricao = descricao or f'Crédito de {quantidade} tokens'
            transacao.ordem_id = ordem_id
            transacao.codigo_unico = str(uuid.uuid4()).replace('-', '')
            transacao.origem_user_id = origem_user_id
            transacao.admin_id = admin_id
            db.session.add(transacao)
            
            novo_saldo = float(carteira.saldo)
            logging.info(f"TokenService.add_tokens: {quantidade} tokens adicionados para usuário {user_id}. Novo saldo: {novo_saldo}")
            
            return True, novo_saldo
            
        except Exception as e:
            logging.error(f"TokenService.add_tokens error: {e}")
            return False, 0.0
    
    @staticmethod
    def remove_tokens(user_id: int, quantidade: float, descricao: str = "",
                      ordem_id: Optional[int] = None) -> Tuple[bool, float]:
        """
        Remove tokens da carteira do usuário
        
        Args:
            user_id: ID do usuário
            quantidade: Quantidade de tokens a remover
            descricao: Descrição da transação
            ordem_id: ID da ordem relacionada (opcional)
            
        Returns:
            Tuple[bool, float]: (sucesso, novo_saldo)
        """
        try:
            # Validações
            if quantidade <= 0:
                logging.error(f"TokenService.remove_tokens: Quantidade inválida {quantidade}")
                return False, 0.0
            
            carteira = CarteiraToken.query.filter_by(user_id=user_id).first()
            if not carteira or carteira.saldo < Decimal(str(quantidade)):
                logging.warning(f"TokenService.remove_tokens: Saldo insuficiente para usuário {user_id}")
                return False, 0.0
            
            # Remover tokens
            carteira.saldo -= Decimal(str(quantidade))
            
            # Log da transação com código único
            transacao = TransacaoToken()
            transacao.user_id = user_id
            transacao.tipo = 'debito'
            transacao.quantidade = quantidade
            transacao.descricao = descricao or f'Débito de {quantidade} tokens'
            transacao.ordem_id = ordem_id
            transacao.codigo_unico = str(uuid.uuid4()).replace('-', '')
            db.session.add(transacao)
            
            novo_saldo = float(carteira.saldo)
            logging.info(f"TokenService.remove_tokens: {quantidade} tokens removidos de usuário {user_id}. Novo saldo: {novo_saldo}")
            
            return True, novo_saldo
            
        except Exception as e:
            logging.error(f"TokenService.remove_tokens error: {e}")
            return False, 0.0
    
    @staticmethod
    def block_tokens_guarantee(user_id: int, quantidade: float, descricao: str = "",
                               ordem_id: Optional[int] = None) -> Tuple[bool, float]:
        """
        Bloqueia tokens como garantia (move do saldo disponível para garantia)
        
        Args:
            user_id: ID do usuário
            quantidade: Quantidade de tokens a bloquear
            descricao: Descrição da transação
            ordem_id: ID da ordem relacionada (opcional)
            
        Returns:
            Tuple[bool, float]: (sucesso, novo_saldo_disponivel)
        """
        try:
            # Validações
            if quantidade <= 0:
                logging.error(f"TokenService.block_tokens_guarantee: Quantidade inválida {quantidade}")
                return False, 0.0
            
            carteira = CarteiraToken.query.filter_by(user_id=user_id).first()
            if not carteira or carteira.saldo < Decimal(str(quantidade)):
                logging.warning(f"TokenService.block_tokens_guarantee: Saldo insuficiente para usuário {user_id}")
                return False, 0.0
            
            # Mover tokens de disponível para garantia
            carteira.saldo -= Decimal(str(quantidade))
            carteira.saldo_garantia += Decimal(str(quantidade))
            
            # Log da transação com código único
            transacao = TransacaoToken()
            transacao.user_id = user_id
            transacao.tipo = 'debito'
            transacao.quantidade = quantidade
            transacao.descricao = f'Bloqueio em garantia: {descricao}' if descricao else f'Bloqueio de {quantidade} tokens em garantia'
            transacao.ordem_id = ordem_id
            transacao.codigo_unico = str(uuid.uuid4()).replace('-', '')
            db.session.add(transacao)
            
            novo_saldo = float(carteira.saldo)
            logging.info(f"TokenService.block_tokens_guarantee: {quantidade} tokens bloqueados para usuário {user_id}. Saldo disponível: {novo_saldo}")
            
            return True, novo_saldo
            
        except Exception as e:
            logging.error(f"TokenService.block_tokens_guarantee error: {e}")
            return False, 0.0
    
    @staticmethod
    def release_tokens_guarantee(user_id: int, quantidade: float, descricao: str = "",
                                 ordem_id: Optional[int] = None) -> Tuple[bool, float]:
        """
        Libera tokens da garantia de volta ao saldo disponível
        
        Args:
            user_id: ID do usuário
            quantidade: Quantidade de tokens a liberar
            descricao: Descrição da transação
            ordem_id: ID da ordem relacionada (opcional)
            
        Returns:
            Tuple[bool, float]: (sucesso, novo_saldo_disponivel)
        """
        try:
            # Validações
            if quantidade <= 0:
                logging.error(f"TokenService.release_tokens_guarantee: Quantidade inválida {quantidade}")
                return False, 0.0
            
            carteira = CarteiraToken.query.filter_by(user_id=user_id).first()
            if not carteira or carteira.saldo_garantia < Decimal(str(quantidade)):
                logging.warning(f"TokenService.release_tokens_guarantee: Garantia insuficiente para usuário {user_id}")
                return False, 0.0
            
            # Mover tokens de garantia para disponível
            carteira.saldo_garantia -= Decimal(str(quantidade))
            carteira.saldo += Decimal(str(quantidade))
            
            # Log da transação com código único
            transacao = TransacaoToken()
            transacao.user_id = user_id
            transacao.tipo = 'credito'
            transacao.quantidade = quantidade
            transacao.descricao = f'Liberação de garantia: {descricao}' if descricao else f'Liberação de {quantidade} tokens da garantia'
            transacao.ordem_id = ordem_id
            transacao.codigo_unico = str(uuid.uuid4()).replace('-', '')
            db.session.add(transacao)
            
            novo_saldo = float(carteira.saldo)
            logging.info(f"TokenService.release_tokens_guarantee: {quantidade} tokens liberados para usuário {user_id}. Saldo disponível: {novo_saldo}")
            
            return True, novo_saldo
            
        except Exception as e:
            logging.error(f"TokenService.release_tokens_guarantee error: {e}")
            return False, 0.0
    
    @staticmethod
    def debit_tokens_guarantee(user_id: int, quantidade: float, descricao: str = "",
                               ordem_id: Optional[int] = None) -> Tuple[bool, float]:
        """
        Debita tokens da garantia (remove permanentemente)
        
        Args:
            user_id: ID do usuário
            quantidade: Quantidade de tokens a debitar
            descricao: Descrição da transação
            ordem_id: ID da ordem relacionada (opcional)
            
        Returns:
            Tuple[bool, float]: (sucesso, novo_saldo_garantia)
        """
        try:
            # Validações
            if quantidade <= 0:
                logging.error(f"TokenService.debit_tokens_guarantee: Quantidade inválida {quantidade}")
                return False, 0.0
            
            carteira = CarteiraToken.query.filter_by(user_id=user_id).first()
            if not carteira or carteira.saldo_garantia < Decimal(str(quantidade)):
                logging.warning(f"TokenService.debit_tokens_guarantee: Garantia insuficiente para usuário {user_id}")
                return False, 0.0
            
            # Remover tokens da garantia permanentemente
            carteira.saldo_garantia -= Decimal(str(quantidade))
            
            # Log da transação com código único
            transacao = TransacaoToken()
            transacao.user_id = user_id
            transacao.tipo = 'debito'
            transacao.quantidade = quantidade
            transacao.descricao = f'Débito de garantia: {descricao}' if descricao else f'Débito de {quantidade} tokens da garantia'
            transacao.ordem_id = ordem_id
            transacao.codigo_unico = str(uuid.uuid4()).replace('-', '')
            db.session.add(transacao)
            
            novo_saldo_garantia = float(carteira.saldo_garantia)
            logging.info(f"TokenService.debit_tokens_guarantee: {quantidade} tokens debitados da garantia de usuário {user_id}. Garantia restante: {novo_saldo_garantia}")
            
            return True, novo_saldo_garantia
            
        except Exception as e:
            logging.error(f"TokenService.debit_tokens_guarantee error: {e}")
            return False, 0.0
    
    @staticmethod
    def transfer_tokens(from_user_id: int, to_user_id: int, quantidade: float,
                        descricao: str = "", ordem_id: Optional[int] = None) -> Tuple[bool, str]:
        """
        Transfere tokens entre usuários
        
        Args:
            from_user_id: ID do usuário que envia
            to_user_id: ID do usuário que recebe
            quantidade: Quantidade de tokens a transferir
            descricao: Descrição da transferência
            ordem_id: ID da ordem relacionada (opcional)
            
        Returns:
            Tuple[bool, str]: (sucesso, mensagem)
        """
        try:
            # Validações
            if quantidade <= 0:
                return False, "Quantidade deve ser positiva"
            
            if from_user_id == to_user_id:
                return False, "Não é possível transferir para si mesmo"
            
            # Verificar se remetente tem saldo
            if not TokenService.has_sufficient_balance(from_user_id, quantidade):
                return False, "Saldo insuficiente do remetente"
            
            # Criar transação de débito no remetente
            carteira_origem = CarteiraToken.query.filter_by(user_id=from_user_id).first()
            carteira_origem.saldo -= Decimal(str(quantidade))
            
            transacao_debito = TransacaoToken()
            transacao_debito.user_id = from_user_id
            transacao_debito.tipo = 'debito'
            transacao_debito.quantidade = quantidade
            transacao_debito.descricao = f'Transferência para usuário {to_user_id}: {descricao}'
            transacao_debito.ordem_id = ordem_id
            transacao_debito.codigo_unico = str(uuid.uuid4()).replace('-', '')
            transacao_debito.origem_user_id = to_user_id  # Para onde os tokens estão indo
            db.session.add(transacao_debito)
            
            # Forçar flush para obter o ID da transação de débito
            db.session.flush()
            
            # Criar transação de crédito no destinatário
            carteira_destino = CarteiraToken.query.filter_by(user_id=to_user_id).first()
            if not carteira_destino:
                carteira_destino = CarteiraToken()
                carteira_destino.user_id = to_user_id
                carteira_destino.saldo = Decimal('0.0')
                carteira_destino.saldo_garantia = Decimal('0.0')
                db.session.add(carteira_destino)
            
            carteira_destino.saldo += Decimal(str(quantidade))
            
            transacao_credito = TransacaoToken()
            transacao_credito.user_id = to_user_id
            transacao_credito.tipo = 'credito'
            transacao_credito.quantidade = quantidade
            transacao_credito.descricao = f'Transferência de usuário {from_user_id}: {descricao}'
            transacao_credito.ordem_id = ordem_id
            transacao_credito.codigo_unico = str(uuid.uuid4()).replace('-', '')
            transacao_credito.origem_user_id = from_user_id  # De onde os tokens vieram
            transacao_credito.transacao_origem_id = transacao_debito.id  # Conecta com a transação de débito
            db.session.add(transacao_credito)
            
            logging.info(f"TokenService.transfer_tokens: {quantidade} tokens transferidos de {from_user_id} para {to_user_id}")
            return True, "Transferência realizada com sucesso"
            
        except Exception as e:
            logging.error(f"TokenService.transfer_tokens error: {e}")
            return False, f"Erro interno: {str(e)}"
    
    @staticmethod
    def get_admin_balance() -> float:
        """
        Obtém o saldo de tokens do administrador
        
        Returns:
            float: Saldo de tokens do admin
        """
        try:
            admin = AdminUser.query.filter_by(papel='admin').first()
            if not admin:
                return 0.0
            
            admin_user = User.query.filter_by(email=admin.email).first()
            if not admin_user:
                return 0.0
            
            return TokenService.get_balance(admin_user.id)
            
        except Exception as e:
            logging.error(f"TokenService.get_admin_balance error: {e}")
            return 0.0
    
    @staticmethod
    def sell_tokens_to_user(user_id: int, quantidade: float, descricao: str = "") -> Tuple[bool, str]:
        """
        Vende tokens do admin para um usuário (operação de compra de tokens)
        
        Args:
            user_id: ID do usuário comprador
            quantidade: Quantidade de tokens a vender
            descricao: Descrição da venda
            
        Returns:
            Tuple[bool, str]: (sucesso, mensagem)
        """
        try:
            # Obter admin
            admin = AdminUser.query.filter_by(papel='admin').first()
            if not admin:
                return False, "Administrador não encontrado"
            
            admin_user = User.query.filter_by(email=admin.email).first()
            if not admin_user:
                return False, "Conta de administrador não encontrada"
            
            # Verificar se admin tem tokens suficientes
            if not TokenService.has_sufficient_balance(admin_user.id, quantidade):
                return False, f"Admin não possui tokens suficientes. Saldo disponível: {TokenService.get_balance(admin_user.id):.2f}"
            
            # Realizar transferência
            sucesso, mensagem = TokenService.transfer_tokens(
                admin_user.id,
                user_id,
                quantidade,
                descricao or f"Venda de {quantidade} tokens para usuário {user_id}"
            )
            
            if sucesso:
                logging.info(f"TokenService.sell_tokens_to_user: Admin vendeu {quantidade} tokens para usuário {user_id}")
            
            return sucesso, mensagem
            
        except Exception as e:
            logging.error(f"TokenService.sell_tokens_to_user error: {e}")
            return False, f"Erro interno: {str(e)}"