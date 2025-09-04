#!/usr/bin/env python3
"""
Sistema de Verificação Automática do Combinado
Executa testes completos e gera relatório de status
"""

import os
import sys
import json
import datetime
import requests
from typing import Dict, List, Tuple
import psycopg2
from urllib.parse import urlparse

class SystemVerifier:
    """Verificador automático do sistema Combinado"""
    
    def __init__(self):
        self.base_url = "http://localhost:5000"
        self.db_url = os.environ.get('DATABASE_URL')
        self.results = {
            "timestamp": datetime.datetime.now().isoformat(),
            "tests_passed": 0,
            "tests_failed": 0,
            "warnings": [],
            "errors": [],
            "status": "UNKNOWN"
        }
    
    def check_server(self) -> bool:
        """Verifica se o servidor está respondendo"""
        try:
            response = requests.get(self.base_url, timeout=5)
            if response.status_code == 200:
                print("✅ Servidor online")
                self.results["tests_passed"] += 1
                return True
            else:
                print(f"❌ Servidor retornou código {response.status_code}")
                self.results["errors"].append(f"Servidor retornou código {response.status_code}")
                self.results["tests_failed"] += 1
                return False
        except Exception as e:
            print(f"❌ Erro ao conectar ao servidor: {e}")
            self.results["errors"].append(f"Erro ao conectar ao servidor: {str(e)}")
            self.results["tests_failed"] += 1
            return False
    
    def check_database(self) -> bool:
        """Verifica conexão e integridade do banco de dados"""
        if not self.db_url:
            print("❌ DATABASE_URL não configurada")
            self.results["errors"].append("DATABASE_URL não configurada")
            self.results["tests_failed"] += 1
            return False
        
        try:
            # Parse database URL
            result = urlparse(self.db_url)
            connection = psycopg2.connect(
                database=result.path[1:],
                user=result.username,
                password=result.password,
                host=result.hostname,
                port=result.port
            )
            
            cursor = connection.cursor()
            
            # Verificar tabelas essenciais
            tables_to_check = [
                'users', 'admin_users', 'ordens_servico', 
                'wallets', 'wallet_transactions', 'escrow_wallets'
            ]
            
            for table in tables_to_check:
                cursor.execute(f"SELECT COUNT(*) FROM {table}")
                count = cursor.fetchone()[0]
                print(f"✅ Tabela {table}: {count} registros")
                self.results["tests_passed"] += 1
            
            cursor.close()
            connection.close()
            return True
            
        except Exception as e:
            print(f"❌ Erro no banco de dados: {e}")
            self.results["errors"].append(f"Erro no banco de dados: {str(e)}")
            self.results["tests_failed"] += 1
            return False
    
    def check_routes(self) -> Dict[str, int]:
        """Testa rotas principais do sistema"""
        routes_to_test = [
            ('/', 200, 'Home'),
            ('/login', 200, 'Login'),
            ('/register', 200, 'Register'),
            ('/dashboard', 302, 'Dashboard (redirect expected)'),
            ('/wallet', 302, 'Wallet (redirect expected)'),
            ('/admin_login', 200, 'Admin Login'),
        ]
        
        results = {}
        for route, expected_code, description in routes_to_test:
            try:
                response = requests.get(f"{self.base_url}{route}", 
                                      allow_redirects=False, 
                                      timeout=5)
                if response.status_code == expected_code:
                    print(f"✅ {description}: {response.status_code}")
                    self.results["tests_passed"] += 1
                else:
                    print(f"⚠️ {description}: {response.status_code} (esperado {expected_code})")
                    self.results["warnings"].append(
                        f"{description} retornou {response.status_code}, esperado {expected_code}"
                    )
                results[route] = response.status_code
            except Exception as e:
                print(f"❌ Erro ao testar {route}: {e}")
                self.results["errors"].append(f"Erro ao testar {route}: {str(e)}")
                self.results["tests_failed"] += 1
                results[route] = -1
        
        return results
    
    def check_static_files(self) -> bool:
        """Verifica se arquivos estáticos estão acessíveis"""
        static_files = [
            '/static/css/style.css',
            '/static/css/modern-design.css',
            '/static/js/main.js',
            '/static/js/modern.js'
        ]
        
        all_ok = True
        for file in static_files:
            try:
                response = requests.head(f"{self.base_url}{file}", timeout=5)
                if response.status_code == 200:
                    print(f"✅ Arquivo estático {file}")
                    self.results["tests_passed"] += 1
                else:
                    print(f"❌ Arquivo estático {file} não encontrado")
                    self.results["errors"].append(f"Arquivo {file} não encontrado")
                    self.results["tests_failed"] += 1
                    all_ok = False
            except Exception as e:
                print(f"❌ Erro ao verificar {file}: {e}")
                self.results["errors"].append(f"Erro ao verificar {file}: {str(e)}")
                self.results["tests_failed"] += 1
                all_ok = False
        
        return all_ok
    
    def generate_report(self) -> str:
        """Gera relatório final da verificação"""
        total_tests = self.results["tests_passed"] + self.results["tests_failed"]
        success_rate = (self.results["tests_passed"] / total_tests * 100) if total_tests > 0 else 0
        
        if success_rate >= 90:
            self.results["status"] = "✅ EXCELENTE"
            status_emoji = "🟢"
        elif success_rate >= 70:
            self.results["status"] = "⚠️ BOM"
            status_emoji = "🟡"
        elif success_rate >= 50:
            self.results["status"] = "⚠️ REGULAR"
            status_emoji = "🟠"
        else:
            self.results["status"] = "❌ CRÍTICO"
            status_emoji = "🔴"
        
        report = f"""
========================================
   RELATÓRIO DE VERIFICAÇÃO DO SISTEMA
========================================
Data/Hora: {self.results['timestamp']}
Status: {status_emoji} {self.results['status']}

📊 RESUMO DOS TESTES
--------------------
✅ Testes Aprovados: {self.results['tests_passed']}
❌ Testes Falhados: {self.results['tests_failed']}
📈 Taxa de Sucesso: {success_rate:.1f}%

"""
        
        if self.results['warnings']:
            report += "⚠️ AVISOS\n"
            report += "---------\n"
            for warning in self.results['warnings']:
                report += f"• {warning}\n"
            report += "\n"
        
        if self.results['errors']:
            report += "❌ ERROS ENCONTRADOS\n"
            report += "-------------------\n"
            for error in self.results['errors']:
                report += f"• {error}\n"
            report += "\n"
        
        report += """
🎯 RECOMENDAÇÕES
----------------
"""
        
        if success_rate >= 90:
            report += "• Sistema está funcionando perfeitamente!\n"
            report += "• Continue monitorando regularmente.\n"
        elif success_rate >= 70:
            report += "• Sistema operacional com alguns problemas menores.\n"
            report += "• Revise os avisos e corrija quando possível.\n"
        else:
            report += "• ⚠️ ATENÇÃO: Sistema com problemas críticos!\n"
            report += "• Revise os erros imediatamente.\n"
            report += "• Execute verificação detalhada dos componentes.\n"
        
        report += """
========================================
        FIM DO RELATÓRIO
========================================
"""
        
        return report
    
    def run_all_checks(self):
        """Executa todos os testes de verificação"""
        print("\n🔍 Iniciando Verificação Completa do Sistema...")
        print("=" * 50)
        
        print("\n1️⃣ Verificando Servidor...")
        self.check_server()
        
        print("\n2️⃣ Verificando Banco de Dados...")
        self.check_database()
        
        print("\n3️⃣ Verificando Rotas...")
        self.check_routes()
        
        print("\n4️⃣ Verificando Arquivos Estáticos...")
        self.check_static_files()
        
        print("\n" + "=" * 50)
        report = self.generate_report()
        print(report)
        
        # Salvar relatório em arquivo
        with open('last_verification.txt', 'w') as f:
            f.write(report)
        
        # Salvar resultados em JSON
        with open('verification_results.json', 'w') as f:
            json.dump(self.results, f, indent=2)
        
        print("\n📁 Relatório salvo em 'last_verification.txt'")
        print("📊 Resultados detalhados em 'verification_results.json'")
        
        # Retornar código de saída baseado no status
        if self.results["tests_failed"] == 0:
            sys.exit(0)  # Sucesso total
        elif self.results["tests_failed"] <= 3:
            sys.exit(1)  # Problemas menores
        else:
            sys.exit(2)  # Problemas críticos

if __name__ == "__main__":
    verifier = SystemVerifier()
    verifier.run_all_checks()