"""
Migração para adicionar sistema de carteiras digitais
"""

from app import app, db
from models.wallet import Wallet, WalletTransaction, WalletType, EscrowType
from models import User, AdminUser
from services.wallet_service import WalletService
import logging

def migrate():
    """Adiciona colunas e tabelas necessárias para o sistema de carteiras"""
    with app.app_context():
        try:
            # Criar tabelas do sistema de carteiras
            db.create_all()
            logging.info("Tabelas de carteiras criadas com sucesso")
            
            # Adicionar colunas CPF e wallet_address aos usuários existentes se não existirem
            try:
                db.session.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS cpf VARCHAR(14) UNIQUE")
                db.session.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS wallet_address VARCHAR(100) UNIQUE")
                db.session.commit()
                logging.info("Colunas CPF e wallet_address adicionadas aos usuários")
            except Exception as e:
                logging.warning(f"Colunas já existem ou erro ao adicionar: {e}")
                db.session.rollback()
            
            # Criar carteira para o admin se ainda não existir
            admin_user = AdminUser.query.filter_by(papel='admin').first()
            if admin_user:
                user = User.query.filter_by(email=admin_user.email).first()
                if user and not user.wallet_address:
                    # Definir CPF padrão para admin
                    if not user.cpf:
                        user.cpf = "00000000000"  # CPF especial para admin
                    
                    wallet, msg = user.create_wallet()
                    if wallet:
                        logging.info(f"Carteira criada para admin: {wallet.wallet_address}")
                        
                        # Fazer mint inicial de tokens para o admin poder vender
                        initial_amount = 1000.0  # 1000 tokens iniciais
                        success, msg = WalletService.mint_tokens(
                            wallet, 
                            initial_amount, 
                            "Emissão inicial de tokens do sistema"
                        )
                        if success:
                            logging.info(f"Tokens iniciais criados: {initial_amount} TC")
                    else:
                        logging.error(f"Erro ao criar carteira para admin: {msg}")
            
            # Migrar saldos existentes para o novo sistema de carteiras
            from models import CarteiraToken
            carteiras_antigas = CarteiraToken.query.all()
            
            for carteira_antiga in carteiras_antigas:
                user = User.query.get(carteira_antiga.user_id)
                if user and not user.wallet_address:
                    # Gerar CPF fictício baseado no ID se não tiver
                    if not user.cpf:
                        user.cpf = f"{user.id:011d}"  # Gera CPF único baseado no ID
                    
                    # Criar carteira nova
                    wallet, msg = user.create_wallet()
                    if wallet:
                        # Transferir saldo da carteira antiga
                        if carteira_antiga.saldo > 0:
                            # Buscar carteira admin para transferir de lá
                            admin_wallet = WalletService.get_admin_wallet()
                            if admin_wallet:
                                # Primeiro criar os tokens no admin se necessário
                                if admin_wallet.balance_available < carteira_antiga.saldo:
                                    WalletService.mint_tokens(
                                        admin_wallet,
                                        float(carteira_antiga.saldo),
                                        f"Mint para migração de saldo do usuário {user.id}"
                                    )
                                
                                # Transferir para o usuário
                                success, msg = WalletService.transfer(
                                    admin_wallet,
                                    wallet,
                                    float(carteira_antiga.saldo),
                                    f"Migração de saldo do sistema antigo",
                                    None
                                )
                                if success:
                                    logging.info(f"Saldo migrado para usuário {user.id}: {carteira_antiga.saldo} TC")
                        
                        # Migrar saldo em garantia se houver
                        if carteira_antiga.saldo_garantia > 0:
                            WalletService.lock_funds(
                                wallet,
                                float(carteira_antiga.saldo_garantia),
                                "Migração de saldo em garantia"
                            )
                            logging.info(f"Garantia migrada para usuário {user.id}: {carteira_antiga.saldo_garantia} TC")
            
            db.session.commit()
            logging.info("Migração do sistema de carteiras concluída com sucesso")
            return True
            
        except Exception as e:
            db.session.rollback()
            logging.error(f"Erro na migração: {e}")
            return False

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    if migrate():
        print("✅ Migração concluída com sucesso!")
    else:
        print("❌ Erro na migração. Verifique os logs.")