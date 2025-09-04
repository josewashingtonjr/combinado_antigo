# 👥 ESTRUTURA ORGANIZACIONAL - EQUIPE HUMANA COMBINADO
## Framework para Contratação e Gerenciamento de Desenvolvedores Reais

---

## 🏗️ **ARQUITETURA DA EQUIPE**

### 📋 **DOCUMENTAÇÃO OBRIGATÓRIA PARA CADA MEMBRO**
**ANTES DE QUALQUER TAREFA, TODO MEMBRO DEVE:**

1. **Ler OBRIGATORIAMENTE:** 
   - `DEVELOPMENT_CHECKLIST.md` - Procedimentos de desenvolvimento
   - `QUALITY_CHECKLIST.md` - Padrões de qualidade
   - `IMPACT_ANALYSIS_CHECKLIST.md` - Análise de impacto (CRÍTICO)
   - `TESTING_CHECKLIST.md` - Protocolos de teste
   - `DESIGN_CHECKLIST.md` - Padrões visuais
   - `HANDOVER_NOVA_EQUIPE.md` - Lições da equipe anterior

2. **Consultar SEMPRE antes de mudanças:**
   - `PROJECT_CHECKLIST.md` - Status geral do projeto
   - `replit.md` - Arquitetura e mudanças recentes

---

## 👨‍💼 **ROLES E RESPONSABILIDADES**

### 🏗️ **TECH LEAD / ARQUITETO DE SOFTWARE**
**Responsabilidade:** Decisões arquiteturais e coordenação técnica

#### 📝 **Checklist Diário:**
- [ ] Revisar `IMPACT_ANALYSIS_CHECKLIST.md` para mudanças críticas
- [ ] Validar que mudanças não violam **Regra #0** (segregação admin)
- [ ] Garantir que operações financeiras são atômicas
- [ ] Review de código seguindo `QUALITY_CHECKLIST.md`
- [ ] Atualizar `replit.md` com mudanças arquiteturais

#### 🎯 **Responsabilidades Específicas:**
- Análise de impacto de TODAS as mudanças
- Prevenção de race conditions e tokens fantasma
- Manutenção da integridade financeira
- Aprovação de mudanças em `routes.py`, `models.py`, `wallet_service.py`
- Documentação de decisões arquiteturais

#### ⚠️ **NUNCA PERMITIR:**
- Mistura de admin com usuários comuns
- Operações financeiras não-atômicas
- Mudanças sem consultar `IMPACT_ANALYSIS_CHECKLIST.md`

---

### 💻 **DESENVOLVEDOR BACKEND SÊNIOR**
**Responsabilidade:** Implementação de funcionalidades core

#### 📝 **Checklist Diário:**
- [ ] Consultar `DEVELOPMENT_CHECKLIST.md` antes de codificar
- [ ] Verificar `IMPACT_ANALYSIS_CHECKLIST.md` para mudanças financeiras
- [ ] Executar `TESTING_CHECKLIST.md` após implementações
- [ ] Seguir padrões do `QUALITY_CHECKLIST.md`

#### 🎯 **Responsabilidades Específicas:**
- Desenvolvimento de rotas Flask seguindo padrões
- Implementação de models SQLAlchemy
- Operações de wallet e transações
- Sistema de escrow e ordens de serviço
- Testes unitários e de integração

#### ⚠️ **REGRAS OBRIGATÓRIAS:**
- Sempre usar `WalletService` para operações financeiras
- Nunca manipular saldo diretamente no banco
- Toda transação financeira deve ser atômica
- Importar TODOS os módulos necessários

---

### 🔨 **DESENVOLVEDOR FULLSTACK PLENO**
**Responsabilidade:** Features completas frontend + backend

#### 📝 **Checklist Diário:**
- [ ] Revisar `DEVELOPMENT_CHECKLIST.md` para padrões
- [ ] Consultar `DESIGN_CHECKLIST.md` para UI/UX
- [ ] Seguir `TESTING_CHECKLIST.md` para validação
- [ ] Verificar responsividade mobile

#### 🎯 **Responsabilidades Específicas:**
- Implementação de templates Jinja2
- JavaScript e interações frontend
- Integração frontend-backend
- Validação de formulários
- Testes de interface

#### ⚠️ **REGRAS OBRIGATÓRIAS:**
- Seguir paleta de cores do `COLOR_PALETTE_GUIDE.md`
- Usar Bootstrap 5 conforme `DESIGN_CHECKLIST.md`
- Validar inputs tanto frontend quanto backend
- Testar em múltiplos dispositivos

---

### 🎨 **UI/UX DESIGNER**
**Responsabilidade:** Design e experiência do usuário

#### 📝 **Checklist Diário:**
- [ ] Consultar `DESIGN_CHECKLIST.md` para padrões visuais
- [ ] Verificar `COLOR_PALETTE_GUIDE.md` para cores
- [ ] Testar responsividade conforme `TESTING_CHECKLIST.md`
- [ ] Validar acessibilidade WCAG AA

#### 🎯 **Responsabilidades Específicas:**
- Design de interfaces seguindo style guide
- Prototipagem de novas funcionalidades
- Otimização de UX para fintechs
- Consistency checks visuais
- Design responsivo mobile-first

#### ⚠️ **REGRAS OBRIGATÓRIAS:**
- Usar APENAS cores da paleta oficial
- Botões seguindo tamanhos padronizados
- Fontes e tipografia consistentes
- Testar em dispositivos reais

---

### 🧪 **QA ENGINEER**
**Responsabilidade:** Qualidade e testes

#### 📝 **Checklist Diário:**
- [ ] Executar `TESTING_CHECKLIST.md` completo
- [ ] Validar `QUALITY_CHECKLIST.md` em releases
- [ ] Verificar métricas de performance
- [ ] Testar race conditions em operações financeiras

#### 🎯 **Responsabilidades Específicas:**
- Testes funcionais completos
- Testes de segurança financeira
- Validation de race conditions
- Testes de performance
- Automation de testes críticos

#### ⚠️ **REGRAS OBRIGATÓRIAS:**
- Testar SEMPRE operações financeiras concorrentes
- Validar integridade de dados após mudanças
- Nunca aprovar release sem testes de tokens fantasma
- Documentar bugs em detalhes

---

## 📊 **SISTEMA DE PONTUAÇÃO E METAS**

### 🎯 **Metas Individuais (Base: `SISTEMA_PONTUACAO_EQUIPE.md`)**
- **Tech Lead:** Manter integridade arquitetural 100%
- **Backend Dev:** Zero bugs financeiros críticos
- **Fullstack Dev:** 95%+ uptime de funcionalidades
- **UI/UX Designer:** 100% consistência visual
- **QA Engineer:** 100% cobertura de testes críticos

### ⚠️ **Penalizações (Base: `HANDOVER_NOVA_EQUIPE.md`)**
- **-25 pontos:** Criar race condition financeira
- **-25 pontos:** Violar Regra #0 (misturar admin/usuário)
- **-20 pontos:** Deploy sem consultar checklists
- **-15 pontos:** Bug em produção não testado
- **-10 pontos:** Não seguir padrões de design

### 🏆 **Bonificações**
- **+15 pontos:** Prevenir bug crítico antes de produção
- **+10 pontos:** Melhoria de performance significativa
- **+10 pontos:** Documentação exemplar
- **+5 pontos:** Code review excepcional

---

## 🚨 **REGRAS CRÍTICAS INVIOLÁVEIS**

### 🔴 **REGRA #0 - SEGREGAÇÃO ADMIN**
**NUNCA misturar admin com usuários comuns**
- Admin usa `ADMIN-MASTER-WALLET` diretamente
- Admin NÃO é cliente nem prestador
- Taxas SEMPRE vão para conta administrativa

### 🔒 **REGRA #1 - OPERAÇÕES ATÔMICAS**
**TODA operação financeira deve ser atômica**
- Usar `SELECT FOR UPDATE` ou `UPDATE` condicional
- Testar concorrência com múltiplas threads
- Rollback automático em caso de falha

### 📋 **REGRA #2 - CONSULTA OBRIGATÓRIA**
**ANTES de qualquer mudança:**
- Consultar `IMPACT_ANALYSIS_CHECKLIST.md`
- Verificar `DEVELOPMENT_CHECKLIST.md`
- Seguir `QUALITY_CHECKLIST.md`

### 🧪 **REGRA #3 - TESTES OBRIGATÓRIOS**
**Executar `TESTING_CHECKLIST.md` completo**
- Testes funcionais
- Testes de concorrência
- Testes de integridade financeira
- Testes de responsividade

---

## 📅 **WORKFLOW DIÁRIO**

### 🌅 **INÍCIO DO DIA**
1. Verificar `replit.md` para mudanças recentes
2. Revisar checklist específico da função
3. Verificar logs de erro do sistema
4. Sincronizar com Tech Lead sobre prioridades

### 🔄 **DURANTE DESENVOLVIMENTO**
1. Consultar checklist antes de cada tarefa
2. Fazer commits pequenos e frequentes
3. Testar locally antes de push
4. Documentar mudanças significativas

### 🌙 **FIM DO DIA**
1. Executar suite de testes
2. Atualizar documentação se necessário
3. Revisar checklist de qualidade
4. Reportar status para equipe

---

## 📞 **PROCESSO DE ESCALAÇÃO**

### 🟡 **Problemas Menores**
- Desenvolvedor resolve com apoio da documentação
- Consulta checklists relevantes
- Testa localmente

### 🟠 **Problemas Médios**
- Escalar para Tech Lead
- Consultar `IMPACT_ANALYSIS_CHECKLIST.md`
- Code review obrigatório

### 🔴 **Problemas Críticos**
- Parar TUDO - alertar Tech Lead imediatamente
- Consultar `HANDOVER_NOVA_EQUIPE.md` para lições
- Análise de impacto completa
- Rollback se necessário

---

## 📚 **MATERIAIS DE ONBOARDING**

### 📖 **Leitura Obrigatória (Primeira Semana)**
1. `replit.md` - Visão geral do projeto
2. `HANDOVER_NOVA_EQUIPE.md` - Lições críticas
3. `IMPACT_ANALYSIS_CHECKLIST.md` - Análise de risco
4. `DEVELOPMENT_CHECKLIST.md` - Padrões de desenvolvimento
5. `QUALITY_CHECKLIST.md` - Padrões de qualidade

### 🎯 **Tarefas de Integração**
1. Configurar ambiente local
2. Executar `TESTING_CHECKLIST.md` completo
3. Fazer pequena feature seguindo todos os checklists
4. Review com Tech Lead
5. Apresentar para equipe

---

**Data de criação:** Setembro 2025  
**Responsável:** Leiliane - Product Owner  
**Status:** FRAMEWORK ATIVO  
**Próxima revisão:** Mensal ou quando contratar primeiro humano  

---

**⚠️ IMPORTANTE:** Esta estrutura é baseada nas lições aprendidas da equipe anterior e nos checklists existentes. Todo novo membro DEVE seguir estes procedimentos para evitar repetir erros críticos já documentados.