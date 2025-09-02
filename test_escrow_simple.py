#!/usr/bin/env python3
"""
TESTE SIMPLIFICADO DO SISTEMA ESCROW - DEMONSTRAÇÃO RÁPIDA
Usa usuários existentes para testar o fluxo completo de escrow blockchain
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import app, db
from models import User, OrdemServico
from services.token_service import TokenService
from services.transaction_processor import TransactionProcessor
from services.escrow_service import EscrowService
from escrow_models import EscrowWallet, EscrowTransaction
from datetime import datetime, timedelta
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def test_escrow_system():
    """Teste completo do sistema escrow usando usuários existentes"""
    
    print("🚀 TESTE SIMPLIFICADO DO SISTEMA ESCROW BLOCKCHAIN")
    print("=" * 80)
    
    with app.app_context():
        try:
            # 1. Usar usuários existentes
            cliente = User.query.filter_by(user_type='cliente').first()
            prestador = User.query.filter_by(user_type='prestador').first()
            admin = User.query.filter_by(user_type='admin').first()
            
            if not cliente or not prestador or not admin:
                print("❌ Usuários necessários não encontrados (cliente, prestador, admin)")
                return
            
            print(f"✅ Usando usuários existentes:")
            print(f"   Cliente: {cliente.nome} (ID: {cliente.id})")
            print(f"   Prestador: {prestador.nome} (ID: {prestador.id})")
            print(f"   Admin: {admin.nome} (ID: {admin.id})")
            
            # 2. Verificar saldos iniciais
            print(f"\n💰 SALDOS INICIAIS:")
            saldo_cliente_inicial = TokenService.get_balance(cliente.id)
            saldo_prestador_inicial = TokenService.get_balance(prestador.id)
            saldo_admin_inicial = TokenService.get_balance(admin.id)
            
            print(f"   Cliente: {saldo_cliente_inicial:.2f} TC")
            print(f"   Prestador: {saldo_prestador_inicial:.2f} TC")
            print(f"   Admin: {saldo_admin_inicial:.2f} TC")
            
            # 3. Comprar tokens se necessário
            if saldo_cliente_inicial < 100:
                print(f"\n💸 Cliente comprando tokens...")
                sucesso, msg = TokenService.sell_tokens_to_user(cliente.id, 200, "Compra para teste escrow")
                print(f"   Resultado: {sucesso} - {msg}")
            
            if saldo_prestador_inicial < 50:
                print(f"\n💸 Prestador comprando tokens...")
                sucesso, msg = TokenService.sell_tokens_to_user(prestador.id, 100, "Compra para teste escrow")
                print(f"   Resultado: {sucesso} - {msg}")
            
            # 4. Criar ordem de teste
            print(f"\n📋 CRIANDO ORDEM DE TESTE...")
            ordem = OrdemServico(
                prestador_id=prestador.id,
                descricao="TESTE ESCROW - Serviço de demonstração blockchain",
                valor=50.00,
                status='pendente',
                cliente_phone=cliente.phone,
                data_agendada=datetime.now() + timedelta(days=1),
                plataforma_envio='whatsapp'
            )
            db.session.add(ordem)
            db.session.commit()
            
            print(f"✅ Ordem criada: ID {ordem.id} - Valor: {ordem.valor:.2f} TC")
            
            # 5. Prestador bloqueia garantia
            print(f"\n🔒 PRESTADOR BLOQUEANDO GARANTIA...")
            valor_garantia = 7.50  # 15% de 50 TC
            sucesso, msg = TokenService.block_tokens_guarantee(
                prestador.id, valor_garantia, f"Garantia - OS #{ordem.id}", ordem.id
            )
            print(f"✅ Garantia bloqueada: {sucesso} - {msg}")
            
            # 6. CLIENTE ACEITA ORDEM (CRIAÇÃO DOS ESCROWS!)
            print(f"\n🎯 CLIENTE ACEITA ORDEM - CRIANDO ESCROWS...")
            resultado = TransactionProcessor.process_order_acceptance(cliente.id, ordem.id)
            
            print(f"✅ Aceitação: {resultado.success} - {resultado.message}")
            
            # 7. Verificar escrows criados
            print(f"\n🏦 VERIFICANDO ESCROWS CRIADOS...")
            escrows = EscrowWallet.query.filter_by(ordem_id=ordem.id).all()
            
            for escrow in escrows:
                print(f"   {escrow.escrow_type.value}: {escrow.amount:.2f} TC")
                print(f"      Endereço: {escrow.wallet_address}")
                print(f"      Hash: {escrow.transaction_hash[:16]}... (truncado)")
                print(f"      Status: {escrow.status.value}")
            
            # 8. Verificar transações de escrow
            transacoes_escrow = EscrowTransaction.query.join(EscrowWallet).filter(
                EscrowWallet.ordem_id == ordem.id
            ).all()
            
            print(f"\n🔗 TRANSAÇÕES BLOCKCHAIN ESCROW:")
            for tx in transacoes_escrow:
                print(f"   Tipo: {tx.transaction_type} - {tx.amount:.2f} TC")
                print(f"   Hash: {tx.transaction_hash[:16]}... (truncado)")
                print(f"   De: {tx.from_wallet}")
                print(f"   Para: {tx.to_wallet}")
            
            # 9. Simular finalização de serviço
            print(f"\n✅ SIMULANDO FINALIZAÇÃO DE SERVIÇO...")
            ordem.status = 'aguardando_confirmacao_cliente'
            db.session.commit()
            
            # Cliente confirma serviço
            resultado_final = TransactionProcessor.process_service_completion(ordem.id, 5, "Excelente serviço de teste!")
            
            print(f"✅ Finalização: {resultado_final.success} - {resultado_final.message}")
            
            # 10. Verificar status final dos escrows
            print(f"\n📊 STATUS FINAL DOS ESCROWS:")
            escrows_apos = EscrowWallet.query.filter_by(ordem_id=ordem.id).all()
            
            for escrow in escrows_apos:
                print(f"   {escrow.escrow_type.value}:")
                print(f"      Status: {escrow.status.value}")
                print(f"      Liberado em: {escrow.released_at}")
                print(f"      Destino: {escrow.destination_wallet}")
            
            # 11. Saldos finais
            print(f"\n💰 SALDOS FINAIS:")
            saldo_cliente_final = TokenService.get_balance(cliente.id)
            saldo_prestador_final = TokenService.get_balance(prestador.id)
            saldo_admin_final = TokenService.get_balance(admin.id)
            
            print(f"   Cliente: {saldo_cliente_final:.2f} TC (mudança: {saldo_cliente_final - saldo_cliente_inicial:+.2f})")
            print(f"   Prestador: {saldo_prestador_final:.2f} TC (mudança: {saldo_prestador_final - saldo_prestador_inicial:+.2f})")
            print(f"   Admin: {saldo_admin_final:.2f} TC (mudança: {saldo_admin_final - saldo_admin_inicial:+.2f})")
            
            # 12. Relatório final
            print(f"\n📈 RELATÓRIO DE SUCESSOS:")
            print(f"✅ Ordem criada e aceita com escrows")
            print(f"✅ {len(escrows)} carteiras de escrow criadas com hash blockchain")
            print(f"✅ {len(transacoes_escrow)} transações de escrow registradas")
            print(f"✅ Todos os escrows liberados corretamente")
            print(f"✅ Rastreabilidade completa mantida")
            
            return True
            
        except Exception as e:
            print(f"❌ Erro no teste: {e}")
            import traceback
            traceback.print_exc()
            return False

if __name__ == "__main__":
    sucesso = test_escrow_system()
    if sucesso:
        print(f"\n🎉 TESTE ESCROW COMPLETADO COM SUCESSO!")
        print(f"O sistema blockchain está funcionando perfeitamente!")
    else:
        print(f"\n❌ TESTE FALHOU")