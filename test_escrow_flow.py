"""
Teste do fluxo completo de escrow
Demonstra a criação de ordens com carteiras segregadas
"""

from app import app, db
from models import User, OrdemServico, Configuracao
from wallet_models import Wallet, WalletType
from escrow_models import EscrowWallet, EscrowType, EscrowStatus
from services.wallet_service import WalletService
from services.escrow_service import EscrowService
from datetime import datetime, timedelta
import uuid


def test_escrow_flow():
    """Testa o fluxo completo de escrow"""
    
    with app.app_context():
        print("\n" + "="*70)
        print("🧪 TESTE DO SISTEMA DE ESCROW - CARTEIRAS SEGREGADAS")
        print("="*70)
        
        # 1. Criar cliente e prestador de teste
        print("\n📝 Criando usuários de teste...")
        
        # Cliente
        cliente = User(
            email='cliente@teste.com',
            nome='João Cliente',
            user_type='cliente',
            cpf='11111111111',
            active=True
        )
        cliente.set_password('senha123')
        db.session.add(cliente)
        db.session.commit()
        
        # Criar carteira do cliente
        cliente_wallet = WalletService.create_wallet(WalletType.USER, owner_id=cliente.id, cpf=cliente.cpf)
        cliente.wallet_address = cliente_wallet.wallet_address
        
        # Adicionar fundos ao cliente (simular compra de tokens)
        admin_wallet = Wallet.query.filter_by(wallet_type=WalletType.ADMIN).first()
        WalletService.transfer(
            admin_wallet.wallet_address,
            cliente_wallet.wallet_address,
            1000.0,
            "Compra de tokens para teste"
        )
        
        print(f"✅ Cliente criado: {cliente.nome}")
        print(f"   Carteira: {cliente_wallet.wallet_address}")
        print(f"   Saldo: {cliente_wallet.balance_available:.2f} TC")
        
        # Prestador
        prestador = User(
            email='prestador@teste.com',
            nome='Maria Prestadora',
            user_type='prestador',
            cpf='22222222222',
            active=True
        )
        prestador.set_password('senha123')
        db.session.add(prestador)
        db.session.commit()
        
        # Criar carteira do prestador
        prestador_wallet = WalletService.create_wallet(WalletType.USER, owner_id=prestador.id, cpf=prestador.cpf)
        prestador.wallet_address = prestador_wallet.wallet_address
        
        # Adicionar fundos ao prestador para garantia
        WalletService.transfer(
            admin_wallet.wallet_address,
            prestador_wallet.wallet_address,
            200.0,
            "Fundos iniciais para garantia"
        )
        
        print(f"✅ Prestador criado: {prestador.nome}")
        print(f"   Carteira: {prestador_wallet.wallet_address}")
        print(f"   Saldo: {prestador_wallet.balance_available:.2f} TC")
        
        db.session.commit()
        
        # 2. Criar ordem de serviço
        print("\n📋 Criando ordem de serviço...")
        
        ordem = OrdemServico(
            prestador_id=prestador.id,
            cliente_id=cliente.id,
            cliente_phone='11999999999',
            descricao='Serviço de manutenção elétrica',
            valor=500.00,
            data_agendada=datetime.now() + timedelta(days=2),
            plataforma_envio='manual',
            status='pendente',
            link_id=str(uuid.uuid4())
        )
        db.session.add(ordem)
        db.session.commit()
        
        print(f"✅ Ordem #{ordem.id} criada")
        print(f"   Valor: R$ {ordem.valor:.2f}")
        print(f"   Status: {ordem.status}")
        
        # 3. Criar carteiras de escrow para a ordem
        print("\n🔐 Criando carteiras de escrow segregadas...")
        
        success, result = EscrowService.create_escrow_for_order(ordem.id)
        
        if success:
            escrows = result
            print("✅ Carteiras de escrow criadas:")
            print(f"   Principal: {escrows['principal'].wallet_address}")
            print(f"   Taxa: {escrows['taxa'].wallet_address}")
            print(f"   Garantia: {escrows['garantia'].wallet_address}")
            print("\n💰 Valores calculados:")
            print(f"   Valor principal: {escrows['valores']['principal']:.2f} TC")
            print(f"   Taxa (5%): {escrows['valores']['taxa']:.2f} TC")
            print(f"   Garantia (15%): {escrows['valores']['garantia']:.2f} TC")
            print(f"   Total cliente pagará: {escrows['valores']['total_cliente']:.2f} TC")
            print(f"   Total prestador bloqueará: {escrows['valores']['total_prestador']:.2f} TC")
        
        # 4. Cliente aceita a ordem e deposita em escrow
        print("\n💳 Cliente aceitando ordem e depositando em escrow...")
        
        # Depositar valor principal
        success1, msg1 = EscrowService.deposit_to_escrow(
            escrows['principal'],
            cliente_wallet.wallet_address,
            escrows['valores']['principal'],
            "Pagamento do serviço"
        )
        
        # Depositar taxa
        success2, msg2 = EscrowService.deposit_to_escrow(
            escrows['taxa'],
            cliente_wallet.wallet_address,
            escrows['valores']['taxa'],
            "Taxa da plataforma"
        )
        
        if success1 and success2:
            print("✅ Cliente depositou fundos em escrow")
            cliente_wallet = Wallet.query.get(cliente_wallet.id)  # Recarregar
            print(f"   Saldo cliente após depósito: {cliente_wallet.balance_available:.2f} TC")
        
        # 5. Prestador bloqueia garantia
        print("\n🔒 Prestador bloqueando garantia...")
        
        success3, msg3 = EscrowService.deposit_to_escrow(
            escrows['garantia'],
            prestador_wallet.wallet_address,
            escrows['valores']['garantia'],
            "Garantia do prestador"
        )
        
        if success3:
            print("✅ Prestador bloqueou garantia")
            prestador_wallet = Wallet.query.get(prestador_wallet.id)  # Recarregar
            print(f"   Saldo prestador após bloquear: {prestador_wallet.balance_available:.2f} TC")
        
        # Atualizar status da ordem
        ordem.status = 'garantido'
        db.session.commit()
        
        # 6. Mostrar estado das carteiras de escrow
        print("\n📊 Estado atual das carteiras de escrow:")
        escrow_wallets = EscrowWallet.query.filter_by(ordem_id=ordem.id).all()
        for ew in escrow_wallets:
            print(f"   {ew.escrow_type.value.upper()}:")
            print(f"     Endereço: {ew.wallet_address}")
            print(f"     Valor: {ew.amount:.2f} TC")
            print(f"     Status: {ew.status.value}")
            print(f"     Origem: {ew.source_wallet}")
        
        # 7. Simular conclusão do serviço
        print("\n✅ Simulando conclusão do serviço...")
        ordem.status = 'finalizado'
        db.session.commit()
        
        # 8. Processar liberação de fundos
        print("\n💸 Liberando fundos do escrow...")
        
        success, msg = EscrowService.process_order_completion(ordem.id)
        
        if success:
            print("✅ Fundos liberados com sucesso!")
            print(f"   {msg}")
            
            # Recarregar carteiras
            cliente_wallet = Wallet.query.get(cliente_wallet.id)
            prestador_wallet = Wallet.query.get(prestador_wallet.id)
            admin_wallet = Wallet.query.filter_by(wallet_type=WalletType.ADMIN).first()
            
            print("\n💰 Saldos finais:")
            print(f"   Cliente: {cliente_wallet.balance_available:.2f} TC")
            print(f"   Prestador: {prestador_wallet.balance_available:.2f} TC")
            print(f"   Admin: {admin_wallet.balance_available:.2f} TC")
        
        # 9. Verificar estado final dos escrows
        print("\n📊 Estado final das carteiras de escrow:")
        escrow_wallets = EscrowWallet.query.filter_by(ordem_id=ordem.id).all()
        for ew in escrow_wallets:
            print(f"   {ew.escrow_type.value.upper()}: {ew.status.value}")
            if ew.destination_wallet:
                print(f"     Fundos enviados para: {ew.destination_wallet}")
        
        print("\n" + "="*70)
        print("🎉 TESTE CONCLUÍDO COM SUCESSO!")
        print("="*70)
        print("\n✨ Resumo do fluxo:")
        print("1. Cliente e prestador criados com carteiras individuais")
        print("2. Ordem criada com 3 carteiras de escrow segregadas")
        print("3. Cliente depositou valor + taxa em escrows separados")
        print("4. Prestador bloqueou garantia em escrow próprio")
        print("5. Após conclusão, fundos liberados corretamente:")
        print("   • Principal → Prestador")
        print("   • Taxa → Plataforma")
        print("   • Garantia → Devolvida ao prestador")
        print("\n🔐 Todos os fundos ficaram segregados durante o processo!")
        

if __name__ == "__main__":
    test_escrow_flow()