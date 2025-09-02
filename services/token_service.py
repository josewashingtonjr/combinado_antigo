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
from models import User, TransacaoToken, AdminUser
from services.wallet_service import WalletService
from wallet_models import WalletType


class TokenService:
    """Serviço centralizado para todas as operações com tokens"""
    
    @staticmethod
    def validate_token_creation(quantidade: float, tipo: str, user_id: int, 
                               origem_user_id: Optional[int] = None, 
                               admin_id: Optional[int] = None) -> Tuple[bool, str]:
        """
        Valida se a criação de tokens é válida seguindo regras rigorosas:
        - Clientes só podem receber tokens: do admin (compra/transferência) ou de outros usuários
        - Prestadores podem receber de: admin, clientes ou outros prestadores
        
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
            user_receptor = User.query.get(user_id)
            if not user_receptor:
                return False, f"Usuário receptor {user_id} não encontrado"
            
            # Crédito por admin (criação administrativa ou venda)
            if admin_id:
                admin = AdminUser.query.get(admin_id)
                if admin and admin.papel == 'admin':
                    # Admin pode dar tokens para qualquer usuário
                    return True, ""
                else:
                    return False, "Admin inválido para criação de tokens"
            
            # Crédito por transferência de outro usuário
            if origem_user_id:
                origem_user = User.query.get(origem_user_id)
                if not origem_user:
                    return False, f"Usuário origem {origem_user_id} não encontrado"
                
                # Verificar se o usuário de origem tem saldo suficiente
                if not TokenService.has_sufficient_balance(origem_user_id, quantidade):
                    return False, f"Usuário origem {origem_user_id} não tem saldo suficiente"
                
                # REGRA ESPECÍFICA: Se o receptor é CLIENTE
                if user_receptor.is_cliente() and not user_receptor.is_prestador():
                    # Cliente só pode receber de admin ou outros usuários (não de sistema)
                    if origem_user.is_admin():
                        return True, ""  # Admin pode transferir para cliente
                    elif origem_user.id != user_receptor.id:
                        return True, ""  # Outros usuários podem transferir para cliente
                    else:
                        return False, "Usuário não pode transferir para si mesmo"
                
                # Para prestadores: podem receber de qualquer usuário
                return True, ""
            
            # Crédito sem origem identificada (PROIBIDO)
            return False, "VIOLAÇÃO: Crédito de tokens deve ter origem válida (admin ou transferência de usuário)"
        
        # Outros tipos de transação (débito, etc.) são normalmente válidos
        return True, ""
    
    @staticmethod
    def validate_user_transfer(from_user_id: int, to_user_id: int, quantidade: float) -> Tuple[bool, str]:
        """
        Valida transferência entre usuários seguindo regras específicas
        
        Args:
            from_user_id: ID do usuário que envia
            to_user_id: ID do usuário que recebe
            quantidade: Quantidade de tokens
            
        Returns:
            Tuple[bool, str]: (é_válido, mensagem_erro)
        """
        from_user = User.query.get(from_user_id)
        to_user = User.query.get(to_user_id)
        
        if not from_user or not to_user:
            return False, "Usuário de origem ou destino não encontrado"
        
        # Verificar saldo suficiente
        if not TokenService.has_sufficient_balance(from_user_id, quantidade):
            return False, "Saldo insuficiente do remetente"
        
        # REGRA: Admin pode transferir para qualquer um
        if from_user.is_admin():
            return True, ""
        
        # REGRA: Usuários normais só podem transferir seus próprios tokens
        # (não podem criar tokens do nada)
        if from_user_id == to_user_id:
            return False, "Não é possível transferir para si mesmo"
        
        # REGRA: Clientes só podem receber de admin ou outros usuários
        if to_user.is_cliente() and not to_user.is_prestador():
            # Cliente pode receber de qualquer usuário (incluindo admin)
            return True, ""
        
        # REGRA: Prestadores podem receber de qualquer usuário
        if to_user.is_prestador():
            return True, ""
        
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
        # Usar carteira digital Wallet
        wallet = WalletService.get_user_wallet(user_id)
        if wallet:
            return float(wallet.balance_available)
        
        # Se for admin, buscar carteira admin
        user = User.query.get(user_id)
        if user and user.is_admin():
            admin_wallet = WalletService.get_admin_wallet()
            if admin_wallet:
                return float(admin_wallet.balance_available)
        
        return 0.0
    
    @staticmethod
    def get_guaranteed_balance(user_id: int) -> float:
        """
        Obtém o saldo bloqueado em garantia do usuário
        
        Args:
            user_id: ID do usuário
            
        Returns:
            float: Saldo bloqueado em garantia
        """
        # Usar carteira digital Wallet
        wallet = WalletService.get_user_wallet(user_id)
        if wallet:
            return float(wallet.balance_locked)
        
        # Se for admin, buscar carteira admin
        user = User.query.get(user_id)
        if user and user.is_admin():
            admin_wallet = WalletService.get_admin_wallet()
            if admin_wallet:
                return float(admin_wallet.balance_locked)
        
        return 0.0
    
    @staticmethod
    def get_total_balance(user_id: int) -> float:
        """
        Obtém o saldo total (disponível + garantia) do usuário
        
        Args:
            user_id: ID do usuário
            
        Returns:
            float: Saldo total de tokens
        """
        # Usar carteira digital Wallet
        wallet = WalletService.get_user_wallet(user_id)
        if wallet:
            return float(wallet.balance_available + wallet.balance_locked)
        
        # Se for admin, buscar carteira admin
        user = User.query.get(user_id)
        if user and user.is_admin():
            admin_wallet = WalletService.get_admin_wallet()
            if admin_wallet:
                return float(admin_wallet.balance_available + admin_wallet.balance_locked)
        
        return 0.0
    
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
        Adiciona tokens à carteira do usuário com validação RIGOROSA de origem
        
        REGRA CRÍTICA: Clientes só podem receber tokens de:
        1. Admin (via venda oficial ou transferência administrativa)
        2. Outros usuários (via transferência)
        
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
            
            # Usar Wallet Digital em vez de CarteiraToken
            user = User.query.get(user_id)
            if not user:
                logging.error(f"TokenService.add_tokens: Usuário {user_id} não encontrado")
                return False, 0.0
            
            # Garantir que o usuário tem carteira digital
            if not user.wallet_address:
                wallet, msg = user.create_wallet()
                if not wallet:
                    logging.error(f"TokenService.add_tokens: Falha ao criar carteira - {msg}")
                    return False, 0.0
            
            wallet = WalletService.get_user_wallet(user_id)
            if not wallet:
                # Se for admin, buscar carteira admin
                if user.is_admin():
                    wallet = WalletService.get_admin_wallet()
                
                if not wallet:
                    logging.error(f"TokenService.add_tokens: Carteira não encontrada para usuário {user_id}")
                    return False, 0.0
            
            # Adicionar tokens diretamente ao saldo
            from decimal import Decimal as Dec
            wallet.balance_available += Dec(str(quantidade))
            
            # Log da transação na Wallet
            from wallet_models import WalletTransaction
            transaction = WalletTransaction(
                from_wallet_id=None if admin_id else wallet.id,  # Se for emissão admin, não tem origem
                to_wallet_id=wallet.id,
                amount=Dec(str(quantidade)),
                description=descricao or f'Crédito de {quantidade} tokens',
                transaction_type='credit',
                order_id=ordem_id
            )
            transaction.confirm()
            db.session.add(transaction)
            
            novo_saldo = float(wallet.balance_available)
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
            
            # Usar Wallet Digital em vez de CarteiraToken
            user = User.query.get(user_id)
            if not user:
                logging.error(f"TokenService.remove_tokens: Usuário {user_id} não encontrado")
                return False, 0.0
            
            wallet = WalletService.get_user_wallet(user_id)
            if not wallet:
                # Se for admin, buscar carteira admin
                if user.is_admin():
                    wallet = WalletService.get_admin_wallet()
                
                if not wallet:
                    logging.warning(f"TokenService.remove_tokens: Carteira não encontrada para usuário {user_id}")
                    return False, 0.0
            
            # Verificar saldo
            from decimal import Decimal as Dec
            if wallet.balance_available < Dec(str(quantidade)):
                logging.warning(f"TokenService.remove_tokens: Saldo insuficiente para usuário {user_id}")
                return False, 0.0
            
            # Remover tokens
            wallet.balance_available -= Dec(str(quantidade))
            
            # Log da transação na Wallet
            from wallet_models import WalletTransaction
            transaction = WalletTransaction(
                from_wallet_id=wallet.id,
                to_wallet_id=None,  # Débito não tem destino
                amount=Dec(str(quantidade)),
                description=descricao or f'Débito de {quantidade} tokens',
                transaction_type='debit',
                order_id=ordem_id
            )
            transaction.confirm()
            db.session.add(transaction)
            
            novo_saldo = float(wallet.balance_available)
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
            
            # Usar Wallet Digital
            user = User.query.get(user_id)
            if not user:
                return False, 0.0
            
            wallet = WalletService.get_user_wallet(user_id)
            if not wallet:
                if user.is_admin():
                    wallet = WalletService.get_admin_wallet()
                if not wallet:
                    logging.warning(f"TokenService.block_tokens_guarantee: Carteira não encontrada para usuário {user_id}")
                    return False, 0.0
            
            # Usar WalletService para bloquear fundos
            sucesso, mensagem = WalletService.lock_funds(
                wallet,
                quantidade,
                descricao or f'Bloqueio de {quantidade} tokens em garantia'
            )
            
            if not sucesso:
                logging.warning(f"TokenService.block_tokens_guarantee: {mensagem}")
                return False, 0.0
            
            novo_saldo = float(wallet.balance_available)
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
            
            # Usar Wallet Digital
            user = User.query.get(user_id)
            if not user:
                return False, 0.0
            
            wallet = WalletService.get_user_wallet(user_id)
            if not wallet:
                if user.is_admin():
                    wallet = WalletService.get_admin_wallet()
                if not wallet:
                    logging.warning(f"TokenService.release_tokens_guarantee: Carteira não encontrada para usuário {user_id}")
                    return False, 0.0
            
            # Usar WalletService para desbloquear fundos
            sucesso, mensagem = WalletService.unlock_funds(
                wallet,
                quantidade,
                descricao or f'Liberação de {quantidade} tokens da garantia'
            )
            
            if not sucesso:
                logging.warning(f"TokenService.release_tokens_guarantee: {mensagem}")
                return False, 0.0
            
            novo_saldo = float(wallet.balance_available)
            logging.info(f"TokenService.release_tokens_guarantee: {quantidade} tokens liberados para usuário {user_id}. Saldo disponível: {novo_saldo}")
            
            return True, novo_saldo
            
        except Exception as e:
            logging.error(f"TokenService.release_tokens_guarantee error: {e}")
            return False, 0.0

    @staticmethod
    def transfer_tokens_from_guarantee(from_user_id: int, to_user_id: int, quantidade: float,
                                       descricao: str = "", ordem_id: Optional[int] = None) -> Tuple[bool, str]:
        """
        NOVA FUNÇÃO PDR v2 - Seção 7: Transfere tokens DA GARANTIA de um usuário para o saldo livre de outro
        Esta função implementa o controle correto de escrow/garantia
        
        Args:
            from_user_id: ID do usuário que está pagando (tokens saem da garantia)
            to_user_id: ID do usuário que vai receber (tokens vão para saldo livre)
            quantidade: Quantidade de tokens a transferir
            descricao: Descrição da transação
            ordem_id: ID da ordem relacionada (opcional)
            
        Returns:
            Tuple[bool, str]: (sucesso, mensagem)
        """
        try:
            # Validações básicas
            if quantidade <= 0:
                return False, "Quantidade deve ser positiva"
            
            if from_user_id == to_user_id:
                return False, "Não é possível transferir para o mesmo usuário"
            
            # Verificar carteiras usando Wallet Digital
            from_user = User.query.get(from_user_id)
            to_user = User.query.get(to_user_id)
            
            if not from_user or not to_user:
                return False, "Usuário de origem ou destino não encontrado"
            
            from_wallet = WalletService.get_user_wallet(from_user_id)
            if not from_wallet and from_user.is_admin():
                from_wallet = WalletService.get_admin_wallet()
            
            to_wallet = WalletService.get_user_wallet(to_user_id)
            if not to_wallet and to_user.is_admin():
                to_wallet = WalletService.get_admin_wallet()
            
            # Criar carteira para destinatário se não existir
            if not to_wallet:
                if not to_user.wallet_address:
                    wallet, msg = to_user.create_wallet()
                    if not wallet:
                        return False, f"Falha ao criar carteira para destinatário: {msg}"
                to_wallet = WalletService.get_user_wallet(to_user_id)
            
            if not from_wallet or not to_wallet:
                return False, "Carteira de origem ou destino não encontrada"
            
            # VALIDAÇÃO CRÍTICA: Verificar se há saldo suficiente EM GARANTIA
            if from_wallet.balance_locked < Decimal(str(quantidade)):
                return False, f"Saldo em garantia insuficiente. Disponível: {from_wallet.balance_locked}, Necessário: {quantidade}"
            
            # ESCROW TRANSFER: Garantia → Saldo livre
            from_wallet.balance_locked -= Decimal(str(quantidade))
            to_wallet.balance_available += Decimal(str(quantidade))
            
            # Logs detalhados para auditoria (conforme PDR Seção 7.3)
            # Log do débito de garantia
            transacao_debito = TransacaoToken()
            transacao_debito.user_id = from_user_id
            transacao_debito.tipo = 'debito'
            transacao_debito.quantidade = quantidade
            transacao_debito.descricao = f'Débito de garantia: {descricao}' if descricao else f'Transferência de {quantidade} tokens da garantia'
            transacao_debito.ordem_id = ordem_id
            transacao_debito.codigo_unico = str(uuid.uuid4()).replace('-', '')
            db.session.add(transacao_debito)
            
            # Log do crédito no destino
            transacao_credito = TransacaoToken()
            transacao_credito.user_id = to_user_id
            transacao_credito.tipo = 'credito'
            transacao_credito.quantidade = quantidade
            transacao_credito.descricao = f'Pagamento recebido - {descricao}' if descricao else f'Recebimento de {quantidade} tokens'
            transacao_credito.ordem_id = ordem_id
            transacao_credito.codigo_unico = str(uuid.uuid4()).replace('-', '')
            db.session.add(transacao_credito)
            
            logging.info(f"TokenService.transfer_tokens_from_guarantee: {quantidade} tokens transferidos da garantia do usuário {from_user_id} para usuário {to_user_id}")
            
            return True, "Transferência de garantia realizada com sucesso"
            
        except Exception as e:
            logging.error(f"TokenService.transfer_tokens_from_guarantee error: {e}")
            return False, f"Erro interno: {str(e)}"
    
    @staticmethod
    def validate_guarantee_balance(user_id: int, quantidade_necessaria: float) -> Tuple[bool, str, float]:
        """
        PDR v2 - Seção 7.2: Validação rigorosa de saldo de garantia antes de operações
        
        Args:
            user_id: ID do usuário
            quantidade_necessaria: Quantidade que precisa estar disponível
            
        Returns:
            Tuple[bool, str, float]: (válido, mensagem, saldo_garantia_atual)
        """
        try:
            user = User.query.get(user_id)
            if not user:
                return False, f"Usuário {user_id} não encontrado", 0.0
            
            wallet = WalletService.get_user_wallet(user_id)
            if not wallet and user.is_admin():
                wallet = WalletService.get_admin_wallet()
            
            if not wallet:
                return False, f"Carteira do usuário {user_id} não encontrada", 0.0
            
            saldo_garantia = float(wallet.balance_locked)
            
            if saldo_garantia < quantidade_necessaria:
                return False, f"Saldo em garantia insuficiente. Disponível: {saldo_garantia:.2f} TC, Necessário: {quantidade_necessaria:.2f} TC", saldo_garantia
            
            return True, "Saldo em garantia suficiente", saldo_garantia
            
        except Exception as e:
            logging.error(f"TokenService.validate_guarantee_balance error: {e}")
            return False, f"Erro ao validar saldo: {str(e)}", 0.0

    @staticmethod
    def validate_available_balance(user_id: int, quantidade_necessaria: float) -> Tuple[bool, str, float]:
        """
        PDR v2 - Seção 7.2: Validação rigorosa de saldo disponível antes de operações
        
        Args:
            user_id: ID do usuário
            quantidade_necessaria: Quantidade que precisa estar disponível
            
        Returns:
            Tuple[bool, str, float]: (válido, mensagem, saldo_disponivel_atual)
        """
        try:
            user = User.query.get(user_id)
            if not user:
                return False, f"Usuário {user_id} não encontrado", 0.0
            
            wallet = WalletService.get_user_wallet(user_id)
            if not wallet and user.is_admin():
                wallet = WalletService.get_admin_wallet()
            
            if not wallet:
                return False, f"Carteira do usuário {user_id} não encontrada", 0.0
            
            saldo_disponivel = float(wallet.balance_available)
            
            if saldo_disponivel < quantidade_necessaria:
                return False, f"Saldo disponível insuficiente. Disponível: {saldo_disponivel:.2f} TC, Necessário: {quantidade_necessaria:.2f} TC", saldo_disponivel
            
            return True, "Saldo disponível suficiente", saldo_disponivel
            
        except Exception as e:
            logging.error(f"TokenService.validate_available_balance error: {e}")
            return False, f"Erro ao validar saldo: {str(e)}", 0.0

    @staticmethod
    def emit_tokens_admin(admin_id: int, quantidade: float, descricao: str = "") -> Tuple[bool, str]:
        """
        PDR v3 - RF043: Emite novos tokens no sistema e credita na carteira do Admin
        Esta é uma transação que aumenta o Total_Tokens_In_Circulation
        
        REGRA CRÍTICA: Admin só pode emitir tokens, não criar do nada
        Emissão = Aumento do supply total de tokens no sistema
        
        Args:
            admin_id: ID do admin que está emitindo
            quantidade: Quantidade de tokens a emitir
            descricao: Descrição da emissão
            
        Returns:
            Tuple[bool, str]: (sucesso, mensagem)
        """
        try:
            # Validações básicas
            if quantidade <= 0 or quantidade > 1000000:
                return False, "Quantidade deve ser entre 1 e 1,000,000 tokens"
            
            # Verificar se admin existe
            logging.info(f"Tentando emitir tokens - admin_id: {admin_id}")
            admin = AdminUser.query.get(admin_id)
            
            if not admin:
                logging.error(f"AdminUser com ID {admin_id} não encontrado no banco")
                return False, f"Admin não encontrado (ID: {admin_id})"
            
            if admin.papel != 'admin':
                logging.error(f"AdminUser ID {admin_id} tem papel {admin.papel}, esperado 'admin'")
                return False, f"Usuário não tem papel de administrador"
            
            # Obter conta de usuário do admin
            admin_user = User.query.filter_by(email=admin.email).first()
            if not admin_user:
                return False, "Conta de usuário do admin não encontrada"
            
            # Obter ou criar carteira digital do admin
            if not admin_user.wallet_address:
                wallet, msg = admin_user.create_wallet()
                if not wallet:
                    return False, f"Falha ao criar carteira para admin: {msg}"
            
            admin_wallet = WalletService.get_admin_wallet()
            if not admin_wallet:
                return False, "Carteira do admin não encontrada"
            
            # EMISSÃO: Adicionar tokens na carteira do admin
            admin_wallet.balance_available += Decimal(str(quantidade))
            
            # Registrar transação de emissão (RF043)
            transacao = TransacaoToken()
            transacao.user_id = admin_user.id
            transacao.tipo = 'criacao_admin'  # Tipo correto para emissão administrativa
            transacao.quantidade = quantidade
            transacao.descricao = f'EMISSÃO DE TOKENS: {descricao}' if descricao else f'Emissão de {quantidade} tokens pelo Admin'
            transacao.codigo_unico = str(uuid.uuid4()).replace('-', '')
            transacao.admin_id = admin_id
            db.session.add(transacao)
            
            logging.info(f"TokenService.emit_tokens_admin: {quantidade} tokens emitidos pelo admin {admin_id}")
            
            return True, f"✅ {quantidade:,.0f} tokens emitidos com sucesso!"
            
        except Exception as e:
            logging.error(f"TokenService.emit_tokens_admin error: {e}")
            return False, f"Erro interno: {str(e)}"
    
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
            
            # Usar Wallet Digital
            user = User.query.get(user_id)
            if not user:
                return False, 0.0
            
            wallet = WalletService.get_user_wallet(user_id)
            if not wallet:
                if user.is_admin():
                    wallet = WalletService.get_admin_wallet()
                if not wallet:
                    logging.warning(f"TokenService.debit_tokens_guarantee: Carteira não encontrada para usuário {user_id}")
                    return False, 0.0
            
            # Verificar saldo
            if wallet.balance_locked < Decimal(str(quantidade)):
                logging.warning(f"TokenService.debit_tokens_guarantee: Garantia insuficiente para usuário {user_id}")
                return False, 0.0
            
            # Remover tokens da garantia permanentemente
            wallet.balance_locked -= Decimal(str(quantidade))
            
            # Log da transação na Wallet
            # Para débito de garantia, usar mesma carteira como origem e destino
            from wallet_models import WalletTransaction
            transaction = WalletTransaction(
                from_wallet_id=wallet.id,
                to_wallet_id=wallet.id,  # Usar mesma carteira para débito interno
                amount=Decimal(str(quantidade)),
                description=descricao or f'Débito de {quantidade} tokens da garantia',
                transaction_type='debit_guarantee',  # Tipo específico para débito de garantia
                order_id=ordem_id
            )
            transaction.confirm()
            db.session.add(transaction)
            
            novo_saldo_garantia = float(wallet.balance_locked)
            logging.info(f"TokenService.debit_tokens_guarantee: {quantidade} tokens debitados da garantia de usuário {user_id}. Garantia restante: {novo_saldo_garantia}")
            
            return True, novo_saldo_garantia
            
        except Exception as e:
            logging.error(f"TokenService.debit_tokens_guarantee error: {e}")
            return False, 0.0
    
    @staticmethod
    def transfer_tokens(from_user_id: int, to_user_id: int, quantidade: float,
                        descricao: str = "", ordem_id: Optional[int] = None) -> Tuple[bool, str]:
        """
        Transfere tokens entre usuários com validações rigorosas
        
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
            # Validações básicas
            if quantidade <= 0:
                return False, "Quantidade deve ser positiva"
            
            # Validação rigorosa de transferência
            valido, erro = TokenService.validate_user_transfer(from_user_id, to_user_id, quantidade)
            if not valido:
                logging.error(f"TokenService.transfer_tokens: Transferência rejeitada - {erro}")
                return False, erro
            
            # Usar Wallet Digital para transferência
            from_user = User.query.get(from_user_id)
            to_user = User.query.get(to_user_id)
            
            if not from_user or not to_user:
                return False, "Usuário de origem ou destino não encontrado"
            
            # Obter carteiras
            from_wallet = WalletService.get_user_wallet(from_user_id)
            if not from_wallet and from_user.is_admin():
                from_wallet = WalletService.get_admin_wallet()
            
            to_wallet = WalletService.get_user_wallet(to_user_id)
            if not to_wallet and to_user.is_admin():
                to_wallet = WalletService.get_admin_wallet()
            
            # Criar carteira para destinatário se não existir
            if not to_wallet:
                if not to_user.wallet_address:
                    wallet, msg = to_user.create_wallet()
                    if not wallet:
                        return False, f"Falha ao criar carteira para destinatário: {msg}"
                to_wallet = WalletService.get_user_wallet(to_user_id)
            
            if not from_wallet or not to_wallet:
                return False, "Carteira de origem ou destino não encontrada"
            
            # Usar WalletService para transferência atômica
            sucesso, mensagem = WalletService.transfer(
                from_wallet, 
                to_wallet, 
                quantidade,
                descricao or f'Transferência entre usuários',
                ordem_id
            )
            
            if not sucesso:
                return False, mensagem
            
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
        Venda oficial de tokens do admin para usuário - ÚNICA forma válida de compra
        
        REGRA CRÍTICA: Esta é a única função autorizada para criar novos tokens para clientes
        Implementa validação rigorosa para impedir criação irregular de tokens
        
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
    
    @staticmethod
    def audit_system_balances() -> dict:
        """
        PDR v3 - RF048: Auditoria automática contínua do sistema
        Recalcula saldos baseado em transações e identifica inconsistências
        
        Returns:
            dict: Relatório de auditoria com inconsistências detectadas
        """
        try:
            from sqlalchemy import func
            relatorio = {
                'status': 'OK',
                'inconsistencias': [],
                'resumo': {},
                'usuarios_com_problemas': [],
                'acoes_recomendadas': []
            }
            
            # 1. Verificar saldos calculados vs armazenados
            from wallet_models import Wallet
            usuarios_com_tokens = db.session.query(User.id).join(Wallet, User.wallet_address == Wallet.wallet_address).distinct().all()
            
            for (user_id,) in usuarios_com_tokens:
                # Calcular saldo baseado em transações
                creditos = db.session.query(func.sum(TransacaoToken.quantidade)).filter(
                    TransacaoToken.user_id == user_id,
                    TransacaoToken.tipo == 'credito'
                ).scalar() or 0
                
                debitos = db.session.query(func.sum(TransacaoToken.quantidade)).filter(
                    TransacaoToken.user_id == user_id,
                    TransacaoToken.tipo == 'debito'
                ).scalar() or 0
                
                saldo_calculado = float(creditos - debitos)
                
                # Obter saldo armazenado usando Wallet Digital
                wallet = WalletService.get_user_wallet(user_id)
                if wallet:
                    saldo_armazenado = float(wallet.balance_available + wallet.balance_locked)
                else:
                    # Checar se é admin
                    user = User.query.get(user_id)
                    if user and user.is_admin():
                        admin_wallet = WalletService.get_admin_wallet()
                        if admin_wallet:
                            saldo_armazenado = float(admin_wallet.balance_available + admin_wallet.balance_locked)
                        else:
                            saldo_armazenado = 0.0
                    else:
                        saldo_armazenado = 0.0
                
                if saldo_armazenado > 0:
                    
                    if abs(saldo_calculado - saldo_armazenado) > 0.01:  # Tolerância de R$ 0,01
                        user = User.query.get(user_id)
                        nome_usuario = user.nome if user else f'ID {user_id}'
                        
                        inconsistencia = {
                            'tipo': 'SALDO_INCORRETO',
                            'user_id': user_id,
                            'nome': nome_usuario,
                            'saldo_calculado': saldo_calculado,
                            'saldo_armazenado': saldo_armazenado,
                            'diferenca': saldo_armazenado - saldo_calculado
                        }
                        relatorio['inconsistencias'].append(inconsistencia)
                        relatorio['usuarios_com_problemas'].append(user_id)
            
            # 2. Verificar Total de Tokens em Circulação
            total_carteiras = db.session.query(
                func.sum(Wallet.balance_available + Wallet.balance_locked)
            ).scalar() or 0
            
            total_creditos = db.session.query(
                func.sum(TransacaoToken.quantidade)
            ).filter(TransacaoToken.tipo == 'credito').scalar() or 0
            
            total_debitos = db.session.query(
                func.sum(TransacaoToken.quantidade)
            ).filter(TransacaoToken.tipo == 'debito').scalar() or 0
            
            total_calculado = float(total_creditos - total_debitos)
            total_real = float(total_carteiras)
            
            relatorio['resumo'] = {
                'total_tokens_calculado': total_calculado,
                'total_tokens_armazenado': total_real,
                'diferenca_total': total_real - total_calculado,
                'usuarios_verificados': len(usuarios_com_tokens),
                'inconsistencias_encontradas': len(relatorio['inconsistencias'])
            }
            
            # 3. Verificar transações sem código único
            transacoes_sem_codigo = db.session.query(func.count(TransacaoToken.id)).filter(
                db.or_(
                    TransacaoToken.codigo_unico.is_(None),
                    TransacaoToken.codigo_unico == ''
                )
            ).scalar() or 0
            
            if transacoes_sem_codigo > 0:
                relatorio['inconsistencias'].append({
                    'tipo': 'TRANSACOES_SEM_RASTREAMENTO',
                    'quantidade': transacoes_sem_codigo,
                    'descricao': 'Transações sem código único para rastreabilidade'
                })
            
            # 4. Definir status geral
            if relatorio['inconsistencias']:
                relatorio['status'] = 'PROBLEMA_DETECTADO'
                relatorio['acoes_recomendadas'] = [
                    'Revisar transações dos usuários com problemas',
                    'Executar rebalanceamento de contas',
                    'Verificar logs de sistema para identificar causa raiz'
                ]
            
            return relatorio
            
        except Exception as e:
            logging.error(f"TokenService.audit_system_balances error: {e}")
            return {
                'status': 'ERRO_AUDITORIA',
                'erro': str(e),
                'inconsistencias': [],
                'resumo': {}
            }
    
    @staticmethod
    def fix_balance_inconsistencies(admin_approved: bool = False) -> Tuple[bool, str]:
        """
        PDR v3 - RF049: Ferramenta de ajuste de saldo para corrigir inconsistências
        REGRA DE SEGURANÇA: Só executa correções com aprovação explícita do admin
        
        Args:
            admin_approved: Deve ser True para executar correções
        
        Returns:
            Tuple[bool, str]: (sucesso, relatório)
        """
        try:
            relatorio_auditoria = TokenService.audit_system_balances()
            
            if not relatorio_auditoria['inconsistencias']:
                return True, "✅ Sistema já está consistente. Nenhum ajuste necessário."
            
            # SEGURANÇA: Não corrigir sem aprovação explícita
            if not admin_approved:
                logging.info(f"REBALANCEAMENTO BLOQUEADO - Tentativa sem aprovação: {len(relatorio_auditoria['inconsistencias'])} inconsistências")
                return False, f"⚠️ APROVAÇÃO NECESSÁRIA: {len(relatorio_auditoria['inconsistencias'])} inconsistências encontradas. Execute com aprovação do admin para corrigir."
            
            # LOG INICIAL: Operação autorizada iniciada
            logging.critical(f"🔧 REBALANCEAMENTO AUTORIZADO INICIADO - {len(relatorio_auditoria['inconsistencias'])} correções a serem aplicadas")
            from datetime import datetime
            timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            logging.critical(f"   └─ Timestamp: {timestamp}")
            logging.critical(f"   └─ Aprovação: AUTORIZADA pelo administrador")
            
            correcoes_aplicadas = []
            
            for inconsistencia in relatorio_auditoria['inconsistencias']:
                if inconsistencia['tipo'] == 'SALDO_INCORRETO':
                    user_id = inconsistencia['user_id']
                    saldo_correto = inconsistencia['saldo_calculado']
                    diferenca = inconsistencia['diferenca']
                    
                    # Ajustar saldo na carteira digital
                    wallet = WalletService.get_user_wallet(user_id)
                    if not wallet:
                        user = User.query.get(user_id)
                        if user and user.is_admin():
                            wallet = WalletService.get_admin_wallet()
                    
                    if wallet:
                        # Manter proporção entre saldo livre e garantia
                        saldo_total_atual = float(wallet.balance_available + wallet.balance_locked)
                        if saldo_total_atual > 0:
                            proporcao_livre = float(wallet.balance_available) / saldo_total_atual
                        else:
                            proporcao_livre = 1.0
                        
                        # Recalcular saldos mantendo proporção
                        novo_saldo_livre = Decimal(str(saldo_correto * proporcao_livre))
                        novo_saldo_garantia = Decimal(str(saldo_correto * (1 - proporcao_livre)))
                        
                        wallet.balance_available = novo_saldo_livre
                        wallet.balance_locked = novo_saldo_garantia
                        
                        # LOG DETALHADO: Registrar operação de rebalanceamento
                        logging.warning(f"REBALANCEAMENTO EXECUTADO - Usuário {user_id} ({inconsistencia['nome']})")
                        logging.warning(f"  └─ Saldo anterior: {wallet.balance_available:.2f} + {wallet.balance_locked:.2f} = {saldo_total_atual:.2f} TC")
                        logging.warning(f"  └─ Saldo calculado: {saldo_correto:.2f} TC")
                        logging.warning(f"  └─ Novo saldo livre: {novo_saldo_livre:.2f} TC")
                        logging.warning(f"  └─ Novo saldo garantia: {novo_saldo_garantia:.2f} TC")
                        logging.warning(f"  └─ Diferença corrigida: {diferenca:.2f} TC")
                        
                        # Registrar ajuste na auditoria
                        transacao_ajuste = TransacaoToken()
                        transacao_ajuste.user_id = user_id
                        transacao_ajuste.tipo = 'credito' if diferenca > 0 else 'debito'
                        transacao_ajuste.quantidade = abs(diferenca)
                        transacao_ajuste.descricao = f'REBALANCEAMENTO AUTORIZADO: Ajuste de saldo por inconsistência. Admin aprovou correção de {diferenca:.2f} TC'
                        transacao_ajuste.codigo_unico = str(uuid.uuid4()).replace('-', '')
                        transacao_ajuste.admin_id = None  # Sistema com aprovação
                        db.session.add(transacao_ajuste)
                        
                        correcoes_aplicadas.append(f'Usuário {user_id}: Saldo corrigido de {saldo_total_atual:.2f} para {saldo_correto:.2f} TC')
                        
                        # LOG CRÍTICO: Operação concluída
                        logging.critical(f"REBALANCEAMENTO CONCLUÍDO - Usuário {user_id} ajustado com sucesso")
            
            db.session.commit()
            
            # LOG FINAL: Operação concluída com sucesso
            logging.critical(f"✅ REBALANCEAMENTO FINALIZADO - {len(correcoes_aplicadas)} correções aplicadas com sucesso")
            logging.critical(f"   └─ Timestamp final: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            logging.critical(f"   └─ Todas as transações commitadas no banco de dados")
            
            relatorio_final = f"✅ Rebalanceamento concluído!\n\n"
            relatorio_final += f"Correções aplicadas: {len(correcoes_aplicadas)}\n"
            for correcao in correcoes_aplicadas:
                relatorio_final += f"\u2022 {correcao}\n"
            
            return True, relatorio_final
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"TokenService.fix_balance_inconsistencies error: {e}")
            return False, f"Erro ao rebalancear: {str(e)}"