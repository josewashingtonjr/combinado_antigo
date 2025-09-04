# 🔍 CHECKLIST DE ANÁLISE DE IMPACTO - SISTEMA COMBINADO
## Análise Obrigatória ANTES de Qualquer Mudança

---

## ⚠️ REGRA FUNDAMENTAL
**ANTES DE FAZER QUALQUER MUDANÇA, SEMPRE PERGUNTE:**

1. **Isso pode criar tokens fantasma?**
2. **Isso pode gerar informação inválida?**
3. **Isso pode quebrar a integridade financeira?**
4. **Isso pode causar inconsistência de dados?**
5. **Isso pode afetar a rastreabilidade?**
6. **Isso mistura admin com usuários comuns?**

## 🔴 REGRA ZERO - SEPARAÇÃO ADMIN vs USUÁRIOS
**NUNCA VIOLAR**: Admin é master, não é usuário comum!

### Verificar Antes de Qualquer Mudança:
- [ ] A mudança cria usuário comum para admin? **PROIBIDO**
- [ ] A mudança mistura tabelas AdminUser com User? **PROIBIDO**
- [ ] A mudança permite admin ser cliente/prestador? **PROIBIDO**
- [ ] As taxas vão para ADMIN-MASTER-WALLET? **OBRIGATÓRIO**
- [ ] A segregação admin/usuário está preservada? **OBRIGATÓRIO**

## 🚨 CHECKLIST ANTI-RACE CONDITION
**PREVENÇÃO DE VULNERABILIDADES CRÍTICAS**

### 🔒 VERIFICAÇÕES OBRIGATÓRIAS PARA OPERAÇÕES FINANCEIRAS:
- [ ] **VERIFICAÇÃO + DÉBITO são operações SEPARADAS?** → **PROIBIDO!**
- [ ] **Usa SELECT FOR UPDATE ou UPDATE atômico?** → **OBRIGATÓRIO!**
- [ ] **Testa concorrência com threads simultâneas?** → **OBRIGATÓRIO!**
- [ ] **Valida integridade dos saldos após operação?** → **OBRIGATÓRIO!**
- [ ] **Rollback automático em caso de falha?** → **OBRIGATÓRIO!**

### 📝 CHECKLIST POR TIPO DE OPERAÇÃO:

#### TRANSFERÊNCIAS DE TOKENS:
- [ ] UPDATE com WHERE balance >= amount?
- [ ] RETURNING para verificar se atualizou?
- [ ] Rollback se não conseguiu debitar?
- [ ] Teste de 2+ usuários simultâneos?

#### BLOQUEIO DE FUNDOS:
- [ ] Balance disponível suficiente atomicamente?
- [ ] Lock em nível de banco de dados?
- [ ] Verificação pós-operação de integridade?

#### CRIAÇÃO DE ESCROW:
- [ ] Débito + transferência são atômicos?
- [ ] Não há gap entre verificar e executar?
- [ ] Testa múltiplas ordens simultâneas?

#### LIBERAÇÃO DE PAGAMENTOS:
- [ ] Status da ordem + transferência atômicos?
- [ ] Impossível liberar duas vezes?
- [ ] Auditoria de inconsistências?

### ⚡ TESTES OBRIGATÓRIOS:
- [ ] **Teste de Concorrência** - 2+ threads fazendo a mesma operação
- [ ] **Teste de Integridade** - Soma total antes = depois  
- [ ] **Teste de Falha** - Rollback em cenários de erro
- [ ] **Teste de Performance** - Operação não trava sistema

---

## 🚨 ANÁLISE DE RISCO - TOKENS FANTASMA

### O que são Tokens Fantasma?
Tokens que existem no sistema mas não têm respaldo financeiro real ou foram criados incorretamente.

### Antes de Mudar Código de Wallet/Token, Verificar:
- [ ] A mudança pode criar tokens sem transação correspondente?
- [ ] A mudança pode duplicar saldos?
- [ ] A mudança pode deixar tokens órfãos?
- [ ] A mudança pode permitir criação de tokens sem autorização?
- [ ] A mudança pode causar diferença entre saldo e soma de transações?
- [ ] A mudança afeta o cálculo de balance_available ou balance_locked?
- [ ] A mudança pode criar loop infinito de criação de tokens?

### Ações Preventivas:
1. **SEMPRE** verificar saldo antes e depois
2. **SEMPRE** criar transação para cada movimento
3. **NUNCA** alterar saldo diretamente no banco
4. **SEMPRE** usar WalletService para operações
5. **SEMPRE** validar origem dos tokens

---

## 🔄 ANÁLISE DE RISCO - LIMPEZA DE BANCO DE DADOS

### Antes de Limpar o Banco para Testes, Verificar:
- [ ] **CRÍTICO:** Ao limpar admin_users, SEMPRE criar wallet ADMIN-MASTER-WALLET
- [ ] **CRÍTICO:** Verificar se existe wallet administrativa após limpeza
- [ ] **CRÍTICO:** Garantir saldo inicial correto (1.000.000 tokens)
- [ ] A limpeza pode deixar referências órfãs?
- [ ] A limpeza pode quebrar integridade referencial?
- [ ] As configurações do sistema foram preservadas?

### Procedimento Correto de Limpeza:
1. **SEMPRE** fazer backup antes de limpar
2. **SEMPRE** recriar wallet do admin após limpeza
3. **SEMPRE** verificar saldo da wallet administrativa
4. **NUNCA** deletar configurações do sistema
5. **SEMPRE** testar login do admin após limpeza

### SQL para Restaurar Wallet Admin:
```sql
INSERT INTO wallets (
    wallet_address, wallet_type, owner_id, 
    balance_available, balance_locked, is_active
) VALUES (
    'ADMIN-MASTER-WALLET', 'ADMIN', 0,
    1000000.00, 0.00, true
) ON CONFLICT (wallet_address) DO UPDATE 
SET balance_available = 1000000.00;
```

---

## 💔 ANÁLISE DE RISCO - DADOS INVÁLIDOS

### Antes de Mudar Validações, Verificar:
- [ ] A mudança pode permitir dados NULL onde não deveria?
- [ ] A mudança pode permitir valores negativos?
- [ ] A mudança pode permitir strings vazias?
- [ ] A mudança pode permitir datas futuras inválidas?
- [ ] A mudança pode permitir status impossíveis?
- [ ] A mudança pode criar referências quebradas (foreign keys)?

### Exemplos de Problemas:
```python
# ❌ ERRADO - Pode causar erro se created_at for NULL
{{ wallet.created_at.strftime('%d/%m/%Y') }}

# ✅ CORRETO - Verifica NULL primeiro
{% if wallet.created_at %}
    {{ wallet.created_at.strftime('%d/%m/%Y') }}
{% else %}
    N/A
{% endif %}

# ❌ ERRADO - Pode falhar se wallet for None
{% for wallet in wallets %}
    {{ wallet.balance_available }}
{% endfor %}

# ✅ CORRETO - Verifica objeto existe primeiro
{% for wallet in wallets %}
    {% if wallet %}
        {{ wallet.balance_available if wallet.balance_available else 0 }}
    {% endif %}
{% endfor %}

# ❌ ERRADO - Order by pode falhar com NULL
Wallet.query.order_by(Wallet.created_at.desc()).all()

# ✅ CORRETO - Usa COALESCE para tratar NULL
Wallet.query.order_by(db.desc(db.func.coalesce(Wallet.created_at, db.func.now()))).all()
```

---

## 🔗 ANÁLISE DE RISCO - INTEGRIDADE REFERENCIAL

### Antes de Mudar Models ou Banco, Verificar:
- [ ] A mudança pode criar registros órfãos?
- [ ] A mudança pode quebrar relacionamentos?
- [ ] A mudança pode deletar em cascata incorretamente?
- [ ] A mudança pode criar IDs duplicados?
- [ ] A mudança pode violar constraints?
- [ ] A mudança pode afetar índices?
- [ ] **Valores DEFAULT estão funcionando para INSERT manual?**
- [ ] **Campos com datetime.now() podem ficar NULL em INSERT direto?**

### Tabelas Críticas (NUNCA modificar sem análise completa):
1. **wallets** - Contém todos os saldos
2. **wallet_transactions** - Histórico completo
3. **escrow_wallets** - Garantias bloqueadas
4. **ordens_servico** - Contratos ativos
5. **users** - Dados dos usuários

---

## 💰 ANÁLISE DE RISCO - INTEGRIDADE FINANCEIRA

### Antes de Mudar Lógica Financeira, Verificar:
- [ ] A mudança mantém a equação: ENTRADA = SAÍDA + SALDO?
- [ ] A mudança mantém rastreabilidade completa?
- [ ] A mudança pode causar perda de precisão decimal?
- [ ] A mudança pode criar/destruir valor?
- [ ] A mudança afeta taxas ou penalidades?
- [ ] A mudança pode permitir gasto duplo?
- [ ] A mudança pode permitir saldo negativo não autorizado?

### Equações que SEMPRE devem ser verdadeiras:
```
1. Total de Tokens no Sistema = Soma de todos os saldos
2. Saldo da Wallet = Soma de todas as transações da wallet
3. Tokens Bloqueados <= Saldo Total
4. Entrada de Tokens = Saída de Tokens + Saldos Atuais
```

---

## 🔄 ANÁLISE DE RISCO - ESTADO E FLUXO

### Antes de Mudar Status ou Fluxos, Verificar:
- [ ] A mudança pode criar estados impossíveis?
- [ ] A mudança pode pular etapas obrigatórias?
- [ ] A mudança pode criar loop infinito?
- [ ] A mudança pode deixar processo travado?
- [ ] A mudança respeita a máquina de estados?

### Estados Críticos de Ordem de Serviço:
```
criada -> aguardando_aceitacao -> em_andamento -> 
concluida -> aguardando_confirmacao_cliente -> 
[finalizado | contestado -> em_mediacao -> resolvido]
```

---

## 🔐 ANÁLISE DE RISCO - SEGURANÇA

### Antes de Mudar Autenticação/Autorização, Verificar:
- [ ] A mudança pode permitir acesso não autorizado?
- [ ] A mudança pode expor dados sensíveis?
- [ ] A mudança pode permitir elevação de privilégio?
- [ ] A mudança pode criar backdoor?
- [ ] A mudança pode vazar tokens ou senhas?
- [ ] A mudança mantém audit trail?

---

## 📊 ANÁLISE DE RISCO - PERFORMANCE

### Antes de Mudar Queries ou Lógica, Verificar:
- [ ] A mudança pode criar N+1 queries?
- [ ] A mudança pode causar lock de tabela?
- [ ] A mudança pode criar índice desnecessário?
- [ ] A mudança pode causar memory leak?
- [ ] A mudança pode criar processamento infinito?
- [ ] A mudança pode sobrecarregar o banco?

---

## 🎯 CHECKLIST DE VALIDAÇÃO PÓS-MUDANÇA

### Após Fazer Qualquer Mudança:
1. [ ] Executar verify_system.py
2. [ ] Verificar logs por erros
3. [ ] Testar fluxo completo afetado
4. [ ] Verificar saldos de wallets
5. [ ] Confirmar transações corretas
6. [ ] Validar que não há tokens fantasma
7. [ ] Checar integridade referencial
8. [ ] Confirmar rastreabilidade mantida

---

## 🔴 MUDANÇAS DE ALTO RISCO (Requerem Análise Completa)

### Nunca fazer sem análise detalhada:
1. **Modificar WalletService**
2. **Alterar cálculo de saldos**
3. **Mudar lógica de transações**
4. **Modificar sistema de escrow**
5. **Alterar fluxo de ordens**
6. **Mudar autenticação**
7. **Modificar taxas ou penalidades**
8. **Alterar estrutura de banco**

---

## 📝 TEMPLATE DE ANÁLISE DE IMPACTO

### Para cada mudança significativa, documentar:

```markdown
## Mudança Proposta:
[Descrever a mudança]

## Análise de Risco:
- [ ] Pode criar tokens fantasma? NÃO/SIM (explicar)
- [ ] Pode gerar dados inválidos? NÃO/SIM (explicar)
- [ ] Pode quebrar integridade? NÃO/SIM (explicar)
- [ ] Pode afetar segurança? NÃO/SIM (explicar)
- [ ] Pode impactar performance? NÃO/SIM (explicar)

## Mitigação:
[Como prevenir os riscos identificados]

## Testes Necessários:
[Lista de testes para validar a mudança]

## Rollback Plan:
[Como reverter se der problema]
```

---

## 🛡️ PRINCÍPIOS DE PROTEÇÃO

1. **Princípio da Menor Mudança**: Mudar o mínimo necessário
2. **Princípio da Validação Dupla**: Validar antes E depois
3. **Princípio da Rastreabilidade**: Toda ação deve ser rastreável
4. **Princípio do Fail-Safe**: Se falhar, falhar de forma segura
5. **Princípio da Atomicidade**: Ou tudo ou nada

---

## ⚡ AÇÕES IMEDIATAS EM CASO DE PROBLEMA

### Se Detectar Tokens Fantasma:
1. **PARAR** todas as operações
2. **IDENTIFICAR** origem dos tokens
3. **ISOLAR** wallets afetadas
4. **AUDITAR** todas as transações
5. **CORRIGIR** saldos com base em transações
6. **DOCUMENTAR** o incidente

### Se Detectar Dados Inválidos:
1. **MAPEAR** todos os registros afetados
2. **BACKUP** do estado atual
3. **VALIDAR** integridade referencial
4. **CORRIGIR** dados com scripts seguros
5. **TESTAR** extensivamente
6. **MONITORAR** por recorrência

---

## 📊 MÉTRICAS DE QUALIDADE

### KPIs para Monitorar:
- Zero tokens fantasma
- Zero saldos negativos não autorizados
- 100% das transações rastreáveis
- 100% de integridade referencial
- Zero diferença entre saldos e transações
- Zero estados impossíveis

---

**⚠️ LEMBRETE FINAL:**
> "É melhor gastar 10 minutos analisando o impacto do que 10 horas corrigindo tokens fantasma!"

---

**Última Atualização:** 04/09/2025
**Versão:** 1.0
**Status:** 🔴 OBRIGATÓRIO PARA TODAS AS MUDANÇAS