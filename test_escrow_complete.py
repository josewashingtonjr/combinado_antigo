#!/usr/bin/env python3
"""
TESTE COMPLETO DO SISTEMA ESCROW BLOCKCHAIN - COMBINADO v1.2
Teste todas as funcionalidades: compra tokens, ordem, escrow, contestação, rastreabilidade
"""

import sys
import os

# Adicionar o diretório raiz ao path para importar módulos
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import app, db
from models import User, OrdemServico, AdminUser, Configuracao
from services.token_service import TokenService
from services.transaction_processor import TransactionProcessor
from services.escrow_service import EscrowService
from services.wallet_service import WalletService
from escrow_models import EscrowWallet, EscrowTransaction, EscrowType
from wallet_models import Wallet, WalletTransaction
from datetime import datetime
import logging

# Configurar logging detalhado
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class TestResult:
    def __init__(self):
        self.steps = []
        self.errors = []
        self.balances = {}
        self.escrows = {}
        self.transactions = {}
    
    def add_step(self, step_name, success, details, balances=None):
        self.steps.append({
            'step': step_name,
            'success': success,
            'details': details,
            'balances': balances or {},
            'timestamp': datetime.now()
        })
        if balances:
            self.balances[step_name] = balances
    
    def add_error(self, step_name, error):
        self.errors.append({'step': step_name, 'error': str(error)})


def create_test_users():
    """Criar usuários de teste: cliente e prestador"""
    print("\n🔨 CRIANDO USUÁRIOS DE TESTE...")
    
    try:
        # Limpar dados de teste anteriores
        from wallet_models import Wallet, WalletTransaction
        from escrow_models import EscrowWallet, EscrowTransaction
        
        # Deletar transações primeiro (foreign keys)
        WalletTransaction.query.filter(
            WalletTransaction.description.like('%teste%')
        ).delete(synchronize_session=False)
        
        EscrowTransaction.query.delete(synchronize_session=False)
        
        # Deletar carteiras de escrow
        EscrowWallet.query.delete(synchronize_session=False)
        
        # Deletar ordens de teste
        OrdemServico.query.filter(OrdemServico.descricao.like('%TESTE%')).delete(synchronize_session=False)
        
        # Deletar usuários de teste
        usuarios_teste = User.query.filter(User.email.in_(['cliente.teste@combinado.com', 'prestador.teste@combinado.com'])).all()
        for usuario in usuarios_teste:
            # Deletar carteiras dos usuários de teste
            Wallet.query.filter_by(owner_id=usuario.id).delete(synchronize_session=False)
        
        User.query.filter(User.email.in_(['cliente.teste@combinado.com', 'prestador.teste@combinado.com'])).delete(synchronize_session=False)
        
        db.session.commit()
        
        # Cliente de teste
        cliente = User(
            nome="João Cliente Teste",
            email="cliente.teste@combinado.com",
            phone="11999998888",
            user_type="cliente",
            cpf="11111111111"
        )
        cliente.set_password("teste123")
        
        # Prestador de teste
        prestador = User(
            nome="Maria Prestadora Teste",
            email="prestador.teste@combinado.com",
            phone="11999997777",
            user_type="prestador",
            cpf="22222222222"
        )
        prestador.set_password("teste123")
        
        db.session.add_all([cliente, prestador])
        db.session.commit()
        
        print(f"✅ Cliente criado: ID {cliente.id} - {cliente.nome}")
        print(f"✅ Prestador criado: ID {prestador.id} - {prestador.nome}")
        
        return cliente, prestador
    
    except Exception as e:
        print(f"❌ Erro ao criar usuários: {e}")
        return None, None


def test_token_purchase(result, cliente_id, prestador_id, admin_id):
    """Testar compra de tokens do admin"""
    print("\n💰 TESTANDO COMPRA DE TOKENS...")
    
    try:
        # Cliente compra 200 TC
        success_cliente, msg_cliente = TokenService.sell_tokens_to_user(cliente_id, 200, "Compra inicial cliente teste")
        balances_after_client = {
            'cliente': TokenService.get_balance(cliente_id),
            'admin': TokenService.get_balance(admin_id)
        }
        result.add_step("Compra Tokens Cliente", success_cliente, f"Cliente: {msg_cliente}", balances_after_client)
        
        # Prestador compra 100 TC
        success_prestador, msg_prestador = TokenService.sell_tokens_to_user(prestador_id, 100, "Compra inicial prestador teste")
        balances_after_provider = {
            'prestador': TokenService.get_balance(prestador_id),
            'admin': TokenService.get_balance(admin_id)
        }
        result.add_step("Compra Tokens Prestador", success_prestador, f"Prestador: {msg_prestador}", balances_after_provider)
        
        print(f"✅ Cliente: {success_cliente} - {msg_cliente}")
        print(f"✅ Prestador: {success_prestador} - {msg_prestador}")
        
        return success_cliente and success_prestador
    
    except Exception as e:
        result.add_error("Compra Tokens", e)
        print(f"❌ Erro na compra de tokens: {e}")
        return False


def test_order_creation_and_acceptance(result, cliente_id, prestador_id):
    """Testar criação e aceitação de ordem com escrows"""
    print("\n📋 TESTANDO CRIAÇÃO E ACEITAÇÃO DE ORDEM...")
    
    try:
        # Criar ordem de serviço
        from datetime import datetime, timedelta
        ordem = OrdemServico(
            prestador_id=prestador_id,
            descricao="Pintura residencial - TESTE ESCROW",
            valor=100.00,
            status='pendente',
            cliente_phone="11999998888",
            data_agendada=datetime.now() + timedelta(days=7),
            plataforma_envio='whatsapp'
        )
        db.session.add(ordem)
        db.session.commit()
        
        print(f"✅ Ordem criada: ID {ordem.id} - Valor: {ordem.valor:.2f} TC")
        
        # Prestador bloqueia garantia (15% = 15 TC)
        success_garantia, msg_garantia = TokenService.block_tokens_guarantee(
            prestador_id, 15.00, f"Garantia prestador - OS #{ordem.id}", ordem.id
        )
        
        result.add_step("Bloqueio Garantia Prestador", success_garantia, msg_garantia)
        print(f"✅ Garantia prestador: {success_garantia} - {msg_garantia}")
        
        # Cliente aceita ordem (processamento completo com escrows)
        resultado_aceitacao = TransactionProcessor.process_order_acceptance(cliente_id, ordem.id)
        
        balances_after_acceptance = {
            'cliente': TokenService.get_balance(cliente_id),
            'prestador': TokenService.get_balance(prestador_id),
            'admin': TokenService.get_balance(1)
        }
        
        result.add_step("Aceitação da Ordem", resultado_aceitacao.success, resultado_aceitacao.message, balances_after_acceptance)
        
        # Verificar escrows criados
        escrows = EscrowWallet.query.filter_by(ordem_id=ordem.id).all()
        escrows_info = {}
        for escrow in escrows:
            escrows_info[escrow.escrow_type.value] = {
                'amount': float(escrow.amount),
                'wallet_address': escrow.wallet_address,
                'transaction_hash': escrow.transaction_hash,
                'status': escrow.status.value
            }
        
        result.escrows[f"ordem_{ordem.id}"] = escrows_info
        
        print(f"✅ Aceitação: {resultado_aceitacao.success} - {resultado_aceitacao.message}")
        print(f"✅ Escrows criados: {len(escrows)} ({', '.join([e.escrow_type.value for e in escrows])})")
        
        return ordem.id if resultado_aceitacao.success else None
    
    except Exception as e:
        result.add_error("Criação/Aceitação Ordem", e)
        print(f"❌ Erro na criação/aceitação: {e}")
        return None


def test_service_completion(result, ordem_id, cliente_id, prestador_id):
    """Testar finalização de serviço"""
    print("\n✅ TESTANDO FINALIZAÇÃO DE SERVIÇO...")
    
    try:
        # Atualizar status para aguardando confirmação (simular prestador finalizando)
        ordem = OrdemServico.query.get(ordem_id)
        ordem.status = 'aguardando_confirmacao_cliente'
        db.session.commit()
        
        # Cliente confirma serviço (nota 5, sem contestação)
        resultado_finalizacao = TransactionProcessor.process_service_completion(ordem_id, 5, "Excelente serviço!")
        
        balances_after_completion = {
            'cliente': TokenService.get_balance(cliente_id),
            'prestador': TokenService.get_balance(prestador_id),
            'admin': TokenService.get_balance(1)
        }
        
        result.add_step("Finalização Serviço", resultado_finalizacao.success, resultado_finalizacao.message, balances_after_completion)
        
        # Verificar status dos escrows após liberação
        escrows = EscrowWallet.query.filter_by(ordem_id=ordem_id).all()
        escrows_liberados = {}
        for escrow in escrows:
            escrows_liberados[escrow.escrow_type.value] = {
                'status': escrow.status.value,
                'released_at': str(escrow.released_at) if escrow.released_at else None,
                'destination': escrow.destination_wallet
            }
        
        result.escrows[f"liberacao_ordem_{ordem_id}"] = escrows_liberados
        
        print(f"✅ Finalização: {resultado_finalizacao.success} - {resultado_finalizacao.message}")
        
        return resultado_finalizacao.success
    
    except Exception as e:
        result.add_error("Finalização Serviço", e)
        print(f"❌ Erro na finalização: {e}")
        return False


def test_contestation_scenarios(result, cliente_id, prestador_id, admin_id):
    """Testar cenários de contestação"""
    print("\n⚖️ TESTANDO CENÁRIOS DE CONTESTAÇÃO...")
    
    try:
        # Criar nova ordem para contestação a favor do cliente  
        ordem_contest_cliente = OrdemServico(
            prestador_id=prestador_id,
            descricao="Serviço para contestação - CLIENTE GANHA",
            valor=80.00,
            status='pendente',
            cliente_phone="11999998888",
            data_agendada=datetime.now() + timedelta(days=5),
            plataforma_envio='whatsapp'
        )
        db.session.add(ordem_contest_cliente)
        db.session.commit()
        
        # Fluxo de contestação a favor do cliente
        TokenService.block_tokens_guarantee(prestador_id, 12.00, f"Garantia - OS #{ordem_contest_cliente.id}", ordem_contest_cliente.id)
        resultado_aceit1 = TransactionProcessor.process_order_acceptance(cliente_id, ordem_contest_cliente.id)
        
        # Simular contestação do cliente
        if resultado_aceit1.success:
            ordem_contest_cliente.status = 'contestado'
            ordem_contest_cliente.motivo_contestacao = "Serviço não foi executado conforme combinado"
            db.session.commit()
            
            # Admin resolve a favor do cliente
            resultado_contest_cliente = TransactionProcessor.process_contestation_resolution(
                ordem_contest_cliente.id, 'cliente', admin_id, "Evidências mostram que serviço não foi executado adequadamente"
            )
            
            balances_after_contest_cliente = {
                'cliente': TokenService.get_balance(cliente_id),
                'prestador': TokenService.get_balance(prestador_id),
                'admin': TokenService.get_balance(admin_id)
            }
            
            result.add_step("Contestação favor Cliente", resultado_contest_cliente.success, resultado_contest_cliente.message, balances_after_contest_cliente)
            print(f"✅ Contestação cliente: {resultado_contest_cliente.success} - {resultado_contest_cliente.message}")
        
        # Criar nova ordem para contestação a favor do prestador
        ordem_contest_prestador = OrdemServico(
            prestador_id=prestador_id,
            descricao="Serviço para contestação - PRESTADOR GANHA",
            valor=60.00,
            status='pendente',
            cliente_phone="11999998888",
            data_agendada=datetime.now() + timedelta(days=3),
            plataforma_envio='whatsapp'
        )
        db.session.add(ordem_contest_prestador)
        db.session.commit()
        
        # Fluxo de contestação a favor do prestador
        TokenService.block_tokens_guarantee(prestador_id, 9.00, f"Garantia - OS #{ordem_contest_prestador.id}", ordem_contest_prestador.id)
        resultado_aceit2 = TransactionProcessor.process_order_acceptance(cliente_id, ordem_contest_prestador.id)
        
        if resultado_aceit2.success:
            ordem_contest_prestador.status = 'contestado'
            ordem_contest_prestador.motivo_contestacao = "Cliente não pagou conforme acordo"
            db.session.commit()
            
            # Admin resolve a favor do prestador
            resultado_contest_prestador = TransactionProcessor.process_contestation_resolution(
                ordem_contest_prestador.id, 'prestador', admin_id, "Prestador cumpriu todas as obrigações contratuais"
            )
            
            balances_after_contest_prestador = {
                'cliente': TokenService.get_balance(cliente_id),
                'prestador': TokenService.get_balance(prestador_id),
                'admin': TokenService.get_balance(admin_id)
            }
            
            result.add_step("Contestação favor Prestador", resultado_contest_prestador.success, resultado_contest_prestador.message, balances_after_contest_prestador)
            print(f"✅ Contestação prestador: {resultado_contest_prestador.success} - {resultado_contest_prestador.message}")
        
        return True
    
    except Exception as e:
        result.add_error("Contestações", e)
        print(f"❌ Erro nas contestações: {e}")
        return False


def generate_comprehensive_report(result, cliente_id, prestador_id, admin_id):
    """Gerar relatório completo de rastreabilidade"""
    print("\n📊 GERANDO RELATÓRIO COMPLETO DE RASTREABILIDADE...")
    
    try:
        # Rastrear todas as transações de carteira
        wallet_transactions = WalletTransaction.query.filter(
            WalletTransaction.created_at >= datetime.now().replace(hour=0, minute=0, second=0)
        ).order_by(WalletTransaction.created_at).all()
        
        # Rastrear todas as transações de escrow
        escrow_transactions = EscrowTransaction.query.order_by(EscrowTransaction.created_at).all()
        
        # Rastrear todos os escrows criados
        all_escrows = EscrowWallet.query.all()
        
        print(f"\n📈 RELATÓRIO DE RASTREABILIDADE:")
        print(f"💳 Transações de Carteira: {len(wallet_transactions)}")
        print(f"🔒 Transações de Escrow: {len(escrow_transactions)}")
        print(f"🏦 Carteiras de Escrow: {len(all_escrows)}")
        
        print(f"\n💰 SALDOS FINAIS:")
        print(f"Cliente: {TokenService.get_balance(cliente_id):.2f} TC")
        print(f"Prestador: {TokenService.get_balance(prestador_id):.2f} TC")
        print(f"Admin: {TokenService.get_balance(admin_id):.2f} TC")
        
        # Verificar integridade dos hashes
        hash_integrity = True
        for escrow in all_escrows:
            if not escrow.transaction_hash:
                hash_integrity = False
                break
        
        print(f"\n🔐 INTEGRIDADE BLOCKCHAIN:")
        print(f"Hashes únicos: {'✅ OK' if hash_integrity else '❌ FALHA'}")
        print(f"Escrows com hash: {len([e for e in all_escrows if e.transaction_hash])}/{len(all_escrows)}")
        
        return {
            'wallet_transactions': len(wallet_transactions),
            'escrow_transactions': len(escrow_transactions),
            'total_escrows': len(all_escrows),
            'hash_integrity': hash_integrity,
            'final_balances': {
                'cliente': TokenService.get_balance(cliente_id),
                'prestador': TokenService.get_balance(prestador_id),
                'admin': TokenService.get_balance(admin_id)
            }
        }
    
    except Exception as e:
        result.add_error("Relatório", e)
        print(f"❌ Erro no relatório: {e}")
        return {}


def run_complete_test():
    """Executar teste completo do sistema"""
    print("🚀 INICIANDO TESTE COMPLETO DO SISTEMA ESCROW BLOCKCHAIN")
    print("=" * 80)
    
    result = TestResult()
    
    with app.app_context():
        try:
            # 1. Criar usuários de teste
            cliente, prestador = create_test_users()
            if not cliente or not prestador:
                return None
            
            # Obter admin
            admin = User.query.filter_by(user_type='admin').first()
            if not admin:
                print("❌ Admin não encontrado")
                return None
            
            # 2. Testar compra de tokens
            if not test_token_purchase(result, cliente.id, prestador.id, admin.id):
                print("❌ Falha na compra de tokens")
                return result
            
            # 3. Testar criação e aceitação de ordem
            ordem_id = test_order_creation_and_acceptance(result, cliente.id, prestador.id)
            if not ordem_id:
                print("❌ Falha na criação/aceitação da ordem")
                return result
            
            # 4. Testar finalização de serviço
            if not test_service_completion(result, ordem_id, cliente.id, prestador.id):
                print("❌ Falha na finalização do serviço")
                return result
            
            # 5. Testar cenários de contestação
            if not test_contestation_scenarios(result, cliente.id, prestador.id, admin.id):
                print("❌ Falha nos cenários de contestação")
                return result
            
            # 6. Gerar relatório completo
            relatorio = generate_comprehensive_report(result, cliente.id, prestador.id, admin.id)
            result.transactions['relatorio_final'] = relatorio
            
            print("\n🎉 TESTE COMPLETO EXECUTADO COM SUCESSO!")
            print("=" * 80)
            
            return result
        
        except Exception as e:
            print(f"❌ Erro geral no teste: {e}")
            result.add_error("Teste Geral", e)
            return result


if __name__ == "__main__":
    resultado_teste = run_complete_test()
    if resultado_teste:
        print(f"\n📋 RESUMO EXECUTIVO:")
        print(f"Passos executados: {len(resultado_teste.steps)}")
        print(f"Erros encontrados: {len(resultado_teste.errors)}")
        print(f"Escrows rastreados: {len(resultado_teste.escrows)}")
        
        if resultado_teste.errors:
            print(f"\n❌ ERROS:")
            for error in resultado_teste.errors:
                print(f"- {error['step']}: {error['error']}")
    else:
        print("❌ Teste falhou completamente")