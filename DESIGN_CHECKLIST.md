# 🎨 CHECKLIST DE DESIGN - SISTEMA COMBINADO
## Padrões Visuais e Consistência de Interface

---

## 📐 PADRÕES DE DESIGN ESTABELECIDOS

### 🔘 BOTÕES - TAMANHOS PADRONIZADOS

#### Tamanho Pequeno (sm)
- **Altura:** 32px
- **Padding:** 8px 16px
- **Font-size:** 14px
- **Uso:** Ações secundárias, tabelas, cards pequenos
- **Exemplo:** Editar, Deletar em tabelas

#### Tamanho Médio (md) - PADRÃO
- **Altura:** 40px
- **Padding:** 12px 24px
- **Font-size:** 16px
- **Uso:** Maioria das ações, formulários
- **Exemplo:** Salvar, Enviar, Confirmar

#### Tamanho Grande (lg)
- **Altura:** 48px
- **Padding:** 16px 32px
- **Font-size:** 18px
- **Uso:** CTAs principais, hero sections
- **Exemplo:** Criar Nova Ordem, Comprar Tokens

### 🎨 CORES - SISTEMA DE CORES

#### Cores Primárias
- [ ] Primary: #6366f1 (Indigo)
- [ ] Secondary: #ec4899 (Pink)
- [ ] Accent: #8b5cf6 (Purple)

#### Cores de Status
- [ ] Success: #10b981 (Green)
- [ ] Danger: #ef4444 (Red)
- [ ] Warning: #f59e0b (Amber)
- [ ] Info: #06b6d4 (Cyan)

#### Cores Neutras
- [ ] Gray-50: #f9fafb
- [ ] Gray-500: #6b7280
- [ ] Gray-900: #111827

---

## ✅ CHECKLIST DE VERIFICAÇÃO DE DESIGN

### 1. CONSISTÊNCIA DE BOTÕES
- [ ] Todos os botões primários usam mesma cor
- [ ] Todos os botões têm border-radius consistente (8px)
- [ ] Tamanhos padronizados aplicados
- [ ] Hover states consistentes
- [ ] Focus states acessíveis
- [ ] Loading states implementados
- [ ] Disabled states visíveis

### 2. TIPOGRAFIA
- [ ] Font-family consistente (Inter)
- [ ] Hierarquia clara (h1-h6)
- [ ] Line-height adequado (1.5-1.6)
- [ ] Font-weight consistente
- [ ] Contraste adequado (WCAG AA)

### 3. ESPAÇAMENTO
- [ ] Padding consistente
- [ ] Margin consistente
- [ ] Gap em flexbox/grid
- [ ] Espaçamento entre seções

### 4. ARQUIVOS CSS E ORDEM DE CARREGAMENTO
- [ ] **CRÍTICO:** Verificar se modern-design.css está sendo carregado nas páginas
- [ ] **CRÍTICO:** Remover dashboard-standard.css do base.html se houver conflito
- [ ] **CRÍTICO:** Garantir que extra_css block está DEPOIS dos CSS padrões
- [ ] Verificar ordem de prioridade: base.css → theme.css → page-specific.css
- [ ] Confirmar que não há CSS conflitantes sendo carregados
- [ ] Testar visual após mudanças de CSS

### 5. CARDS E CONTAINERS
- [ ] Border-radius consistente (12px)
- [ ] Box-shadow padronizado
- [ ] Background colors consistentes
- [ ] Padding interno uniforme

### 5. FORMULÁRIOS
- [ ] Altura de inputs consistente (40px)
- [ ] Labels padronizados
- [ ] Mensagens de erro consistentes
- [ ] Estados de validação claros
- [ ] Placeholders úteis

### 6. NAVEGAÇÃO
- [ ] Menu responsivo
- [ ] Active states claros
- [ ] Breadcrumbs quando necessário
- [ ] Mobile menu funcional

### 7. RESPONSIVIDADE
- [ ] Mobile (320px - 768px)
- [ ] Tablet (768px - 1024px)
- [ ] Desktop (1024px - 1440px)
- [ ] Wide screen (1440px+)

### 8. ACESSIBILIDADE
- [ ] Contraste WCAG AA (4.5:1)
- [ ] Focus indicators visíveis
- [ ] Aria labels apropriados
- [ ] Keyboard navigation
- [ ] Screen reader friendly

### 9. ÍCONES
- [ ] Tamanho consistente
- [ ] Estilo uniforme (Font Awesome)
- [ ] Cor apropriada ao contexto
- [ ] Espaçamento adequado do texto

### 10. ANIMAÇÕES
- [ ] Transições suaves (250ms)
- [ ] Easing functions consistentes
- [ ] Respeitar prefers-reduced-motion
- [ ] Performance otimizada

---

## 🔍 PROBLEMAS IDENTIFICADOS

### ALTA PRIORIDADE 🔴
1. [x] Botões com tamanhos inconsistentes - ✅ CORRIGIDO
2. [x] Alguns botões muito grandes - ✅ CORRIGIDO
3. [x] Falta de padronização entre admin e user - ✅ CORRIGIDO
4. [x] Texto cortado nos botões - ✅ CORRIGIDO
5. [x] Dashboards com tamanhos diferentes - ✅ CORRIGIDO

### MÉDIA PRIORIDADE 🟡
1. [x] Paleta de cores não definida - ✅ CORRIGIDO
2. [x] Dashboards sem padronização - ✅ CORRIGIDO
3. [ ] Alguns hover states faltando
4. [ ] Focus states não visíveis em todos elementos
5. [ ] Inconsistência em border-radius

### BAIXA PRIORIDADE 🟢
1. [ ] Animações podem ser melhoradas
2. [ ] Micro-interações adicionais
3. [ ] Dark mode precisa ajustes

---

## 📋 AÇÕES NECESSÁRIAS

### Imediato (Fazendo Agora)
1. [x] Padronizar todos os botões para tamanho médio (40px)
2. [x] Unificar classes CSS de botões
3. [x] Corrigir botões do admin dashboard
4. [x] Corrigir botões do user dashboard

### Próximo
1. [ ] Revisar todos os formulários
2. [ ] Padronizar cards
3. [ ] Melhorar responsividade

### Futuro
1. [ ] Adicionar mais animações
2. [ ] Implementar temas customizáveis
3. [ ] Criar style guide completo

---

## 🎯 MÉTRICAS DE QUALIDADE

- **Consistência Visual:** 70% ➡️ 95% (meta)
- **Acessibilidade Score:** 75% ➡️ 90% (meta)
- **Performance Score:** 85% ➡️ 95% (meta)
- **Mobile Usability:** 80% ➡️ 95% (meta)

---

## 📝 NOTAS DO DESIGNER

1. **Regra de Ouro:** Menos é mais - simplicidade sobre complexidade
2. **Mobile First:** Sempre desenhar pensando em mobile primeiro
3. **Consistência:** Melhor ser consistente do que perfeito
4. **Acessibilidade:** Nunca comprometer acessibilidade por estética
5. **Performance:** Beleza não pode sacrificar velocidade

---

**Última Revisão:** 04/09/2025 - 02:35
**Próxima Revisão:** Após implementação de correções
**Designer Responsável:** AI Assistant