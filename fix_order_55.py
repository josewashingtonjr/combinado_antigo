#!/usr/bin/env python3
"""
Script para corrigir a liberação de tokens da ordem 55 que foi finalizada incorretamente
"""

import os
import sys
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from datetime import datetime

# Adicionar o diretório atual ao path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Importar os models
from app import app, db
from models import OrdemServico, User
from services.wallet_service import WalletService

def fix_order_55():
    """Corrigir a liberação de tokens da ordem 55"""
    
    with app.app_context():
        print("=== Corrigindo liberação de tokens da Ordem 55 ===\n")
        
        # Buscar a ordem
        ordem = OrdemServico.query.get(55)
        if not ordem:
            print("Ordem 55 não encontrada!")
            return
        
        print(f"Ordem #{ordem.id}: {ordem.descricao}")
        print(f"Status: {ordem.status}")
        print(f"Valor: R$ {ordem.valor:.2f}")
        print(f"Prestador ID: {ordem.prestador_id}")
        print(f"Cliente ID: {ordem.cliente_id}")
        
        if ordem.status != 'finalizado':
            print("Ordem não está finalizada, nada a fazer.")
            return
        
        # Buscar prestador e cliente
        prestador = User.query.get(ordem.prestador_id)
        cliente = User.query.get(ordem.cliente_id)
        
        if not prestador or not cliente:
            print("Prestador ou cliente não encontrado!")
            return
        
        print(f"\nPrestador: {prestador.nome}")
        prestador_wallet = WalletService.get_user_wallet(prestador.id)
        if prestador_wallet:
            print(f"  Saldo disponível: {prestador_wallet.balance_available:.2f} TC")
            print(f"  Saldo bloqueado: {prestador_wallet.balance_locked:.2f} TC")
        
        print(f"\nCliente: {cliente.nome}")
        cliente_wallet = WalletService.get_user_wallet(cliente.id)
        if cliente_wallet:
            print(f"  Saldo disponível: {cliente_wallet.balance_available:.2f} TC")
            print(f"  Saldo bloqueado: {cliente_wallet.balance_locked:.2f} TC")
        
        # Calcular valores que deveriam ter sido liberados
        valor_servico = float(ordem.valor)
        
        # Taxa de contestação (15%)
        taxa_contestacao = 0.15
        valor_taxa_contestacao = valor_servico * taxa_contestacao
        
        # Taxa de garantia do prestador (15%)
        taxa_garantia = 0.15
        valor_garantia_prestador = valor_servico * taxa_garantia
        
        print(f"\n=== Correções necessárias ===")
        print(f"Taxa de contestação do cliente não liberada: {valor_taxa_contestacao:.2f} TC")
        print(f"Garantia do prestador não liberada: {valor_garantia_prestador:.2f} TC")
        
        # Liberar taxa de contestação do cliente
        print(f"\n1. Liberando taxa de contestação do cliente...")
        sucesso, msg = WalletService.release_tokens_from_guarantee(
            cliente.id,
            valor_taxa_contestacao,
            f'CORREÇÃO: Liberação de taxa de contestação não utilizada - OS #{ordem.id}',
            ordem.id
        )
        
        if sucesso:
            print(f"   ✓ Taxa de contestação liberada: {valor_taxa_contestacao:.2f} TC")
        else:
            print(f"   ✗ Erro ao liberar taxa: {msg}")
        
        # Liberar garantia do prestador
        print(f"\n2. Liberando garantia do prestador...")
        sucesso, msg = WalletService.release_tokens_from_guarantee(
            prestador.id,
            valor_garantia_prestador,
            f'CORREÇÃO: Liberação de garantia após confirmação - OS #{ordem.id}',
            ordem.id
        )
        
        if sucesso:
            print(f"   ✓ Garantia liberada: {valor_garantia_prestador:.2f} TC")
        else:
            print(f"   ✗ Erro ao liberar garantia: {msg}")
        
        # Confirmar saldos finais
        prestador = User.query.get(ordem.prestador_id)
        cliente = User.query.get(ordem.cliente_id)
        
        print(f"\n=== Saldos após correção ===")
        print(f"Prestador: {prestador.nome}")
        prestador_wallet = WalletService.get_user_wallet(prestador.id)
        if prestador_wallet:
            print(f"  Saldo disponível: {prestador_wallet.balance_available:.2f} TC")
            print(f"  Saldo bloqueado: {prestador_wallet.balance_locked:.2f} TC")
        
        print(f"\nCliente: {cliente.nome}")
        cliente_wallet = WalletService.get_user_wallet(cliente.id)
        if cliente_wallet:
            print(f"  Saldo disponível: {cliente_wallet.balance_available:.2f} TC")
            print(f"  Saldo bloqueado: {cliente_wallet.balance_locked:.2f} TC")
        
        print("\n✓ Correção concluída com sucesso!")

if __name__ == "__main__":
    fix_order_55()