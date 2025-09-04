# 🚀 CHECKLIST DE DESENVOLVIMENTO - SISTEMA COMBINADO
## Guia Completo para Desenvolvimento Padronizado

---

## 📋 ANTES DE COMEÇAR QUALQUER TAREFA

### 1. Verificação Inicial
- [ ] Ler e consultar PROJECT_CHECKLIST.md
- [ ] Verificar REGRAS_DO_SISTEMA.md
- [ ] **⚠️ CONSULTAR IMPACT_ANALYSIS_CHECKLIST.md OBRIGATORIAMENTE**
- [ ] Executar verify_system.py
- [ ] Revisar últimas mudanças em replit.md
- [ ] Verificar status atual do sistema
- [ ] **Analisar se a mudança pode criar tokens fantasma ou dados inválidos**

### 2. Planejamento
- [ ] Identificar funcionalidade a ser desenvolvida
- [ ] Verificar dependências no código
- [ ] Avaliar impacto em outras funcionalidades
- [ ] Criar lista de tarefas específicas
- [ ] Estimar tempo necessário

### 3. Ambiente de Desenvolvimento
- [ ] Servidor rodando sem erros
- [ ] Banco de dados conectado
- [ ] Logs limpos e funcionais
- [ ] Backup de segurança criado

---

## 🔨 DURANTE O DESENVOLVIMENTO

### 1. Padrões de Código Python/Flask
- [ ] Seguir PEP 8 para nomenclatura
- [ ] Usar type hints quando possível
- [ ] Comentários em português claro
- [ ] Funções com docstrings
- [ ] Validação de entrada de dados
- [ ] Tratamento de exceções apropriado
- [ ] Logging para debugging

### 2. Padrões de Banco de Dados
- [ ] Usar SQLAlchemy ORM sempre
- [ ] Nunca SQL direto em produção
- [ ] Transações atômicas (commit/rollback)
- [ ] Validações de foreign keys
- [ ] Índices para queries frequentes
- [ ] **SEMPRE verificar se campos podem ser NULL antes de usar métodos como .strftime()**

### 3. Padrões de Frontend
- [ ] HTML5 semântico
- [ ] CSS modularizado
- [ ] JavaScript vanilla ou jQuery
- [ ] Responsividade mobile-first
- [ ] Acessibilidade WCAG AA

### 4. Segurança
- [ ] Sanitização de inputs
- [ ] Proteção contra SQL injection
- [ ] Proteção contra XSS
- [ ] CSRF tokens em formulários
- [ ] Senhas hasheadas (scrypt)
- [ ] Rate limiting implementado
- [ ] Validação server-side

### 5. Arquitetura de Wallets
- [ ] Usar WalletService para operações
- [ ] Nunca manipular saldo diretamente
- [ ] Sempre criar transações
- [ ] Manter rastreabilidade completa
- [ ] Validar saldos antes de operações

---

## ✅ APÓS O DESENVOLVIMENTO

### 1. Testes
- [ ] Testar funcionalidade principal
- [ ] Testar casos extremos (edge cases)
- [ ] Testar com diferentes usuários
- [ ] Testar em mobile
- [ ] Testar performance
- [ ] Verificar logs de erro

### 2. Code Review
- [ ] Código limpo e legível
- [ ] Sem código comentado desnecessário
- [ ] Sem console.log ou print debug
- [ ] Imports organizados
- [ ] Sem código duplicado

### 3. Documentação
- [ ] Atualizar PROJECT_CHECKLIST.md
- [ ] Atualizar replit.md se necessário
- [ ] Documentar nova funcionalidade
- [ ] Adicionar comentários no código
- [ ] Atualizar SYSTEM_VERIFICATION_REPORT.md

### 4. Verificação Final
- [ ] Executar verify_system.py
- [ ] Revisar todos os checklists
- [ ] Verificar impacto em outras áreas
- [ ] Confirmar que não quebrou nada

---

## 🎯 CHECKLIST POR FUNCIONALIDADE

### Criar Nova Rota/Página
1. [ ] Definir rota em routes.py
2. [ ] Criar template HTML
3. [ ] Adicionar ao menu de navegação
4. [ ] Implementar controle de acesso
5. [ ] Adicionar breadcrumbs se necessário
6. [ ] Testar responsividade
7. [ ] Verificar acessibilidade

### Adicionar Nova Funcionalidade de Wallet
1. [ ] Implementar em WalletService
2. [ ] Criar transação correspondente
3. [ ] Adicionar validações de saldo
4. [ ] Implementar rollback se falhar
5. [ ] Adicionar logs de auditoria
6. [ ] Testar com diferentes valores
7. [ ] Verificar rastreabilidade

### Criar Nova Tabela no Banco
1. [ ] Definir modelo em models.py
2. [ ] Adicionar relacionamentos
3. [ ] Criar índices necessários
4. [ ] Executar db.create_all()
5. [ ] Testar CRUD operations
6. [ ] Adicionar à verificação do sistema

### Implementar Nova Integração
1. [ ] Adicionar configuração em admin
2. [ ] Criar service layer
3. [ ] Implementar error handling
4. [ ] Adicionar retry logic
5. [ ] Criar logs específicos
6. [ ] Documentar API keys necessárias
7. [ ] Testar em ambiente dev

---

## 🐛 CHECKLIST DE DEBUGGING

### Quando Encontrar um Bug
1. [ ] Reproduzir o bug consistentemente
2. [ ] Verificar logs do servidor
3. [ ] Verificar console do navegador
4. [ ] Identificar a causa raiz
5. [ ] Criar teste para o bug
6. [ ] Corrigir o problema
7. [ ] Verificar se não criou novos bugs
8. [ ] Documentar a correção

### Problemas Comuns
- [ ] Verificar session timeout
- [ ] Verificar permissões de usuário
- [ ] Verificar foreign key constraints
- [ ] Verificar saldo de wallet
- [ ] Verificar validações de formulário
- [ ] Verificar CORS se for API
- [ ] Verificar rate limiting

---

## 📊 CHECKLIST DE PERFORMANCE

### Otimizações
- [ ] Queries otimizadas (evitar N+1)
- [ ] Índices no banco de dados
- [ ] Cache implementado onde necessário
- [ ] Imagens otimizadas
- [ ] CSS/JS minificados
- [ ] Lazy loading implementado
- [ ] Paginação em listas grandes

### Métricas
- [ ] Tempo de carregamento < 3s
- [ ] Time to Interactive < 5s
- [ ] Largest Contentful Paint < 2.5s
- [ ] First Input Delay < 100ms
- [ ] Cumulative Layout Shift < 0.1

---

## 🔐 CHECKLIST DE SEGURANÇA

### Validações Obrigatórias
- [ ] Autenticação em todas as rotas protegidas
- [ ] Autorização baseada em roles
- [ ] Validação de inputs no servidor
- [ ] Sanitização de outputs HTML
- [ ] Headers de segurança configurados
- [ ] HTTPS enforced em produção
- [ ] Rate limiting por IP/user

### Dados Sensíveis
- [ ] Nunca logar senhas
- [ ] Nunca expor API keys
- [ ] Usar variáveis de ambiente
- [ ] Criptografar dados sensíveis
- [ ] Audit trail para ações críticas

---

## 📱 CHECKLIST DE RESPONSIVIDADE

### Breakpoints
- [ ] Mobile: 320px - 768px
- [ ] Tablet: 768px - 1024px
- [ ] Desktop: 1024px - 1440px
- [ ] Wide: 1440px+

### Elementos a Verificar
- [ ] Menu navegação
- [ ] Tabelas (scroll horizontal)
- [ ] Formulários
- [ ] Modais
- [ ] Cards e grids
- [ ] Botões e CTAs
- [ ] Imagens e ícones

---

## 🎨 CHECKLIST DE UX/UI

### Interface
- [ ] Feedback visual para ações
- [ ] Loading states implementados
- [ ] Mensagens de erro claras
- [ ] Confirmações para ações destrutivas
- [ ] Estados vazios tratados
- [ ] Tooltips onde necessário
- [ ] Breadcrumbs para navegação

### Acessibilidade
- [ ] Alt text em imagens
- [ ] Aria labels apropriados
- [ ] Navegação por teclado
- [ ] Contraste adequado
- [ ] Focus indicators visíveis
- [ ] Screen reader testado

---

## 📈 CHECKLIST DE MÉTRICAS

### O que Monitorar
- [ ] Uptime do sistema
- [ ] Tempo de resposta das rotas
- [ ] Taxa de erro
- [ ] Uso de memória
- [ ] Queries lentas
- [ ] Falhas de transação
- [ ] Tentativas de acesso negado

### Relatórios
- [ ] Daily: Verificação básica
- [ ] Weekly: Análise de performance
- [ ] Monthly: Relatório completo
- [ ] Critical: Alertas imediatos

---

## 🚀 CHECKLIST DE DEPLOY

### Pré-Deploy
- [ ] Código testado completamente
- [ ] Backup do banco criado
- [ ] Variáveis de ambiente configuradas
- [ ] Dependências atualizadas
- [ ] Migrations executadas
- [ ] Assets compilados

### Pós-Deploy
- [ ] Verificar aplicação online
- [ ] Testar funcionalidades críticas
- [ ] Monitorar logs de erro
- [ ] Verificar performance
- [ ] Confirmar integrações
- [ ] Comunicar time/cliente

---

## 📝 NOTAS IMPORTANTES

1. **Sempre** consultar checklists antes de começar
2. **Nunca** pular etapas de verificação
3. **Documentar** todas as mudanças significativas
4. **Testar** exaustivamente antes de finalizar
5. **Comunicar** problemas imediatamente

---

**Última Atualização:** 04/09/2025 - 02:40
**Responsável:** AI Assistant
**Próxima Revisão:** Mensal ou após mudanças significativas