#!/usr/bin/env python3
"""
Sistema de Testes Automatizados - Plataforma Combinado
Testa TODOS os templates, rotas, formulários e funcionalidades automaticamente
Gera checklist de problemas encontrados
"""

import requests
import time
import json
from urllib.parse import urljoin
import logging

# Configurar logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_URL = 'http://localhost:5000'
TIMEOUT = 10

class TestadorSistemaCompleto:
    def __init__(self):
        self.session = requests.Session()
        self.problemas_encontrados = []
        self.testes_realizados = 0
        self.testes_passou = 0
        
    def adicionar_problema(self, tipo, descricao, detalhes=""):
        """Adiciona problema encontrado à lista"""
        self.problemas_encontrados.append({
            'tipo': tipo,
            'descricao': descricao,
            'detalhes': detalhes
        })
        logger.error(f"❌ PROBLEMA: {tipo} - {descricao}")
    
    def testar_rota(self, path, nome, metodo='GET', dados=None, deve_funcionar=True):
        """Testa uma rota específica"""
        self.testes_realizados += 1
        
        try:
            url = urljoin(BASE_URL, path)
            
            if metodo == 'GET':
                resp = self.session.get(url, timeout=TIMEOUT)
            elif metodo == 'POST':
                resp = self.session.post(url, data=dados, timeout=TIMEOUT)
            
            if deve_funcionar:
                if resp.status_code == 200:
                    logger.info(f"✅ {nome}: OK")
                    self.testes_passou += 1
                    return True
                else:
                    self.adicionar_problema(
                        'ROTA_ERROR', 
                        f"{nome} retornou erro {resp.status_code}",
                        f"URL: {url}, Método: {metodo}"
                    )
                    return False
            else:
                # Teste esperando falha
                if resp.status_code != 200:
                    logger.info(f"✅ {nome}: Falhou como esperado")
                    self.testes_passou += 1
                    return True
                else:
                    self.adicionar_problema(
                        'SEGURANCA_FALHA',
                        f"{nome} deveria falhar mas funcionou",
                        f"URL: {url}, Status: {resp.status_code}"
                    )
                    return False
                    
        except Exception as e:
            self.adicionar_problema(
                'CONEXAO_ERROR',
                f"{nome} - Erro de conexão",
                str(e)
            )
            return False
    
    def testar_templates_principais(self):
        """Testa todos os templates principais"""
        print("\n🔍 TESTANDO TEMPLATES PRINCIPAIS")
        print("=" * 50)
        
        templates_principais = [
            ('/', 'Home/Index'),
            ('/login', 'Login Usuários'),
            ('/register', 'Registro Usuários'),
            ('/admin/login', 'Login Admin'),
            ('/cliente', 'Área Cliente', False),  # Precisa login
            ('/prestador', 'Área Prestador', False),  # Precisa login
            ('/admin', 'Dashboard Admin', False),  # Precisa login admin
        ]
        
        for template in templates_principais:
            path, nome = template[0], template[1]
            deve_funcionar = template[2] if len(template) > 2 else True
            self.testar_rota(path, nome, deve_funcionar=deve_funcionar)
    
    def testar_sistema_convites(self):
        """Testa sistema de convites"""
        print("\n📨 TESTANDO SISTEMA DE CONVITES")
        print("=" * 50)
        
        # Teste URLs de convites (sem login necessário)
        convites_test = [
            ('/convite/TESTE1234', 'Convite Teste 1'),
            ('/convite/ABC123', 'Convite Teste 2'),
            ('/convite/INVALID', 'Convite Inválido'),
        ]
        
        for path, nome in convites_test:
            # Convites devem pelo menos não dar erro 500
            self.testar_rota(path, nome)
    
    def testar_rotas_wallet(self):
        """Testa rotas de wallet (precisam login)"""
        print("\n💰 TESTANDO ROTAS WALLET")
        print("=" * 50)
        
        wallet_routes = [
            ('/wallet', 'Visualizar Wallet', False),
            ('/wallet/buy', 'Comprar Tokens', False),
            ('/wallet/sell', 'Vender Tokens', False),
            ('/wallet/transfer', 'Transferir Tokens', False),
        ]
        
        for path, nome, deve_funcionar in wallet_routes:
            self.testar_rota(path, nome, deve_funcionar=deve_funcionar)
    
    def testar_rotas_admin(self):
        """Testa rotas administrativas"""
        print("\n👨‍💼 TESTANDO ROTAS ADMIN")
        print("=" * 50)
        
        admin_routes = [
            ('/admin/users', 'Gestão Usuários', False),
            ('/admin/tokens', 'Gestão Tokens', False),
            ('/admin/auditoria', 'Auditoria Sistema', False),
            ('/admin/disputas', 'Gestão Disputas', False),
            ('/admin/wallets', 'Gestão Wallets', False),
            ('/admin/configuracoes', 'Configurações', False),
            ('/admin/logs_rebalanceamento', 'Logs Rebalanceamento', False),
        ]
        
        for path, nome, deve_funcionar in admin_routes:
            self.testar_rota(path, nome, deve_funcionar=deve_funcionar)
    
    def testar_rotas_clientes(self):
        """Testa rotas específicas de clientes"""
        print("\n👤 TESTANDO ROTAS CLIENTES")
        print("=" * 50)
        
        cliente_routes = [
            ('/cliente/criar_convite', 'Criar Convite', False),
            ('/cliente/listar_convites', 'Listar Convites', False),
            ('/cliente/ver_convite/1', 'Ver Convite Específico', False),
        ]
        
        for path, nome, deve_funcionar in cliente_routes:
            self.testar_rota(path, nome, deve_funcionar=deve_funcionar)
    
    def testar_rotas_prestadores(self):
        """Testa rotas específicas de prestadores"""
        print("\n🔧 TESTANDO ROTAS PRESTADORES")
        print("=" * 50)
        
        prestador_routes = [
            ('/prestador/criar_ordem', 'Criar Ordem', False),
            ('/prestador/editar_ordem/1', 'Editar Ordem', False),
            ('/prestador/excluir_convite_aceito/1', 'Excluir Convite', False),
        ]
        
        for path, nome, deve_funcionar in prestador_routes:
            # Estas rotas precisam de POST para algumas
            if 'excluir' in path or 'criar' in path:
                self.testar_rota(path, nome, metodo='POST', deve_funcionar=deve_funcionar)
            else:
                self.testar_rota(path, nome, deve_funcionar=deve_funcionar)
    
    def verificar_links_quebrados(self):
        """Verifica se há links quebrados nos templates principais"""
        print("\n🔗 VERIFICANDO LINKS QUEBRADOS")
        print("=" * 50)
        
        # Pegar páginas públicas e verificar links
        paginas_publicas = ['/', '/login', '/register', '/admin/login']
        
        for pagina in paginas_publicas:
            try:
                resp = self.session.get(urljoin(BASE_URL, pagina))
                if resp.status_code == 200:
                    # Verificar se há referências a url_for que podem estar quebradas
                    content = resp.text
                    if 'werkzeug.routing.exceptions.BuildError' in content:
                        self.adicionar_problema(
                            'LINK_QUEBRADO',
                            f"Link quebrado detectado em {pagina}",
                            "Erro de BuildError no template"
                        )
                    elif 'url_for' in content and 'error' in content.lower():
                        self.adicionar_problema(
                            'TEMPLATE_ERROR',
                            f"Possível erro de template em {pagina}",
                            "Referências url_for com problemas"
                        )
                    else:
                        logger.info(f"✅ {pagina}: Links OK")
                        self.testes_passou += 1
                
                self.testes_realizados += 1
                
            except Exception as e:
                self.adicionar_problema(
                    'VERIFICACAO_LINK',
                    f"Erro ao verificar links em {pagina}",
                    str(e)
                )
    
    def testar_formularios_basicos(self):
        """Testa submissão de formulários básicos"""
        print("\n📝 TESTANDO FORMULÁRIOS BÁSICOS")
        print("=" * 50)
        
        # Teste login (deve falhar com credenciais vazias)
        self.testar_rota('/login', 'Login Vazio', 'POST', {}, False)
        self.testar_rota('/admin/login', 'Admin Login Vazio', 'POST', {}, False)
        
        # Teste registro (deve falhar com dados vazios) 
        self.testar_rota('/register', 'Registro Vazio', 'POST', {}, False)
    
    def executar_todos_testes(self):
        """Executa toda a suíte de testes"""
        print("🚀 INICIANDO TESTES AUTOMATIZADOS COMPLETOS")
        print("=" * 60)
        
        # Aguardar servidor estar pronto
        print("⏳ Aguardando servidor...")
        time.sleep(2)
        
        # Executar todos os testes
        self.testar_templates_principais()
        self.testar_sistema_convites()
        self.testar_rotas_wallet()
        self.testar_rotas_admin()
        self.testar_rotas_clientes()
        self.testar_rotas_prestadores()
        self.verificar_links_quebrados()
        self.testar_formularios_basicos()
        
        # Gerar relatório final
        self.gerar_relatorio_final()
    
    def gerar_relatorio_final(self):
        """Gera relatório final com checklist de problemas"""
        print("\n" + "=" * 60)
        print("📊 RELATÓRIO FINAL DE TESTES")
        print("=" * 60)
        
        # Estatísticas
        percentual = (self.testes_passou / self.testes_realizados * 100) if self.testes_realizados > 0 else 0
        print(f"✅ Testes Passaram: {self.testes_passou}/{self.testes_realizados} ({percentual:.1f}%)")
        print(f"❌ Problemas Encontrados: {len(self.problemas_encontrados)}")
        
        # Gerar checklist de correções
        if self.problemas_encontrados:
            print("\n🔧 CHECKLIST DE CORREÇÕES NECESSÁRIAS:")
            print("-" * 50)
            
            # Agrupar por tipo
            problemas_por_tipo = {}
            for problema in self.problemas_encontrados:
                tipo = problema['tipo']
                if tipo not in problemas_por_tipo:
                    problemas_por_tipo[tipo] = []
                problemas_por_tipo[tipo].append(problema)
            
            prioridades = {
                'ROTA_ERROR': '🔴 ALTA',
                'SEGURANCA_FALHA': '🔴 CRÍTICA',
                'LINK_QUEBRADO': '🟡 MÉDIA',
                'TEMPLATE_ERROR': '🟡 MÉDIA',
                'CONEXAO_ERROR': '🟢 BAIXA',
                'VERIFICACAO_LINK': '🟢 BAIXA'
            }
            
            contador = 1
            for tipo, problemas in problemas_por_tipo.items():
                prioridade = prioridades.get(tipo, '🟢 BAIXA')
                print(f"\n{prioridade} - {tipo}:")
                for problema in problemas:
                    print(f"  {contador}. [ ] {problema['descricao']}")
                    if problema['detalhes']:
                        print(f"       Detalhes: {problema['detalhes']}")
                    contador += 1
            
            # Recomendações
            print(f"\n💡 RECOMENDAÇÕES:")
            print("- Corrigir problemas CRÍTICOS e ALTA prioridade primeiro")
            print("- Verificar logs do servidor para detalhes dos erros")
            print("- Testar novamente após cada correção")
            print("- Consultar DEVELOPMENT_CHECKLIST.md antes de corrigir")
            
        else:
            print("\n🎉 PARABÉNS! NENHUM PROBLEMA ENCONTRADO!")
            print("✅ Sistema está funcionando perfeitamente")
            print("✅ Todos os templates carregam sem erro")
            print("✅ Todas as rotas respondem adequadamente")
        
        # Salvar relatório em arquivo
        self.salvar_relatorio_arquivo()
    
    def salvar_relatorio_arquivo(self):
        """Salva relatório detalhado em arquivo"""
        relatorio = {
            'timestamp': time.strftime('%Y-%m-%d %H:%M:%S'),
            'testes_realizados': self.testes_realizados,
            'testes_passou': self.testes_passou,
            'percentual_sucesso': (self.testes_passou / self.testes_realizados * 100) if self.testes_realizados > 0 else 0,
            'problemas_encontrados': self.problemas_encontrados
        }
        
        try:
            with open('relatorio_testes_completo.json', 'w', encoding='utf-8') as f:
                json.dump(relatorio, f, indent=2, ensure_ascii=False)
            print(f"\n💾 Relatório salvo em: relatorio_testes_completo.json")
        except Exception as e:
            print(f"\n⚠️ Erro ao salvar relatório: {e}")

if __name__ == "__main__":
    testador = TestadorSistemaCompleto()
    testador.executar_todos_testes()