# REGRAS CRÍTICAS DO SISTEMA COMBINADO

## ⚠️ CONSULTE ESTE ARQUIVO ANTES DE QUALQUER MODIFICAÇÃO ⚠️

Este documento contém as regras fundamentais que **DEVEM** ser respeitadas em todas as modificações do sistema. Violações dessas regras podem comprometer a integridade financeira e segurança da plataforma.

---

## 🔒 REGRAS DE TOKENS E TRANSAÇÕES FINANCEIRAS

### REGRA CRÍTICA #1: CIRCULAÇÃO DE TOKENS (COMO CRIPTOMOEDA)
**💰 NOVA REGRA DE CIRCULAÇÃO**: Tokens circulam como criptomoeda entre carteiras

**🔄 FLUXO DE CIRCULAÇÃO OBRIGATÓRIO:**
1. **Admin vende tokens** → Usuários (Cliente/Prestador)
2. **Usuários usam tokens** → Pagamentos e serviços
3. **Taxas são cobradas** → Voltam para Admin (CIRCULAÇÃO)
4. **Usuários vendem tokens** → Admin recompra (SAQUE/PIX)
5. **Admin revende tokens** → Novos usuários (NOVA CIRCULAÇÃO)

**✅ ORIGEM PERMITIDA DE TOKENS PARA ADMIN:**
- Vendas oficiais (Admin → Usuários) ❌ Remove tokens do admin
- Taxas de serviço (Usuários → Admin) ✅ Admin recebe de volta
- Penalidades (Usuários → Admin) ✅ Admin recebe de volta
- Recompra de tokens (Usuários → Admin) ✅ Admin compra de volta

```python
# ❌ CÓDIGO PROIBIDO:
TokenService.add_tokens(user_id=123, quantidade=100.0)  # Sem origem!

# ✅ CÓDIGO CORRETO:
TokenService.add_tokens(user_id=123, quantidade=100.0, admin_id=1)  # Com admin
TokenService.transfer_tokens(from_user=456, to_user=123, quantidade=50.0)  # Transferência
```

### REGRA CRÍTICA #2: VALIDAÇÃO OBRIGATÓRIA
**Todas** as operações de crédito de tokens DEVEM passar pela validação:
```python
# SEMPRE usar esta validação antes de creditar tokens
valido, erro = TokenService.validate_token_creation(
    quantidade, 'credito', user_id, origem_user_id, admin_id
)
if not valido:
    return False, erro  # REJEITAR operação
```

### REGRA CRÍTICA #3: CIRCULAÇÃO FINANCEIRA
- **USUÁRIOS podem obter tokens de**:
  1. Admin (via compra oficial - admin perde tokens)
  2. Outros usuários (via transferências/pagamentos)
  3. Sistema de garantias e liberações válidas

- **ADMIN pode obter tokens de**:
  1. Taxas de serviço cobradas dos usuários ✅
  2. Penalidades aplicadas aos prestadores ✅
  3. Recompra de tokens (usuários vendendo de volta) ✅
  4. NUNCA de criação "do nada" ❌

- **USUÁRIOS podem vender tokens**:
  1. De volta para o admin (saque via PIX)
  2. Para outros usuários (transferências)
  3. Para pagamentos de serviços

### REGRA CRÍTICA #4: RASTREAMENTO OBRIGATÓRIO
**Toda transação DEVE ter**:
- `codigo_unico`: UUID para rastreamento
- `origem_user_id` ou `admin_id`: Identificação da origem
- `descricao`: Descrição clara da operação

---

## 🔐 REGRAS DE GARANTIAS E BLOQUEIOS

### REGRA CRÍTICA #5: PRESTADOR SÓ RECEBE APÓS CONFIRMAÇÃO
- Prestador só recebe tokens após confirmação do cliente
- Tokens ficam bloqueados em `saldo_garantia` até resolução
- Status válidos: `aguardando_confirmacao_cliente`, `contestado`, `em_mediacao`

### REGRA CRÍTICA #6: BLOQUEIO DE GARANTIA
- Garantia é debitada diretamente do admin
- Garantia vai diretamente para `saldo_garantia` do prestador
- **NÃO** passar pelo saldo disponível do prestador

```python
# ✅ CÓDIGO CORRETO para garantia:
# 1. Debitar do admin
TokenService.remove_tokens(admin_id, quantidade_garantia)
# 2. Adicionar diretamente à garantia (não ao saldo)
carteira_prestador.saldo_garantia += quantidade_garantia
```

---

## 💰 REGRAS FINANCEIRAS ESPECÍFICAS

### REGRA CRÍTICA #7: DISTRIBUIÇÃO DE TAXAS
- Taxas da plataforma vão para carteira administrativa
- Penalidades de prestadores vão para carteira administrativa
- Admin vende tokens para clientes via sistema automatizado

### REGRA CRÍTICA #8: PRECISÃO MONETÁRIA OBRIGATÓRIA
- **Token Combinado = Real (1:1)**: SEMPRE usar exatamente 2 casas decimais
- **Sempre** usar `Decimal` para cálculos financeiros
- **Sempre** exibir valores com 2 casas decimais: `{valor:.2f}`
- **Sempre** validar quantidade > 0 antes de processar
- **NUNCA** arredondar tokens - 0.50 TC deve permanecer 0.50 TC, não virar 1.00 TC
- **SEMPRE** manter precisão de centavos: 0.01 TC é a menor unidade

---

## 🔄 REGRAS DE FLUXO DE ESTADOS

### REGRA CRÍTICA #9: ESTADOS VÁLIDOS DE ORDEM
```
aguardando_aceite → aceita → em_andamento → 
aguardando_confirmacao_cliente → [avaliado OU contestado] → 
concluido/cancelado
```

### REGRA CRÍTICA #10: MEDIAÇÃO ADMINISTRATIVA
- Apenas admin pode resolver disputas
- Decisão pode ser: aprovar prestador OU reembolsar cliente
- Histórico completo deve ser mantido

---

## 🛡️ REGRAS DE SEGURANÇA

### REGRA CRÍTICA #11: VALIDAÇÃO DE SESSÃO
- Sessions expiram em 30 minutos de inatividade
- Verificar `session.get('last_activity')` em rotas protegidas
- Logout automático por inatividade

### REGRA CRÍTICA #12: VALIDAÇÃO DE PAPÉIS
- Sempre verificar `user.is_admin()`, `user.is_cliente()`, `user.is_prestador()`
- **Nunca** confiar apenas no valor de `session['user_type']`
- Usuários podem ter múltiplos papéis

---

## 📝 REGRAS DE AUDITORIA

### REGRA CRÍTICA #13: LOGGING OBRIGATÓRIO
```python
# SEMPRE logar operações críticas:
logging.info(f"TokenService: {quantidade} tokens transferidos de {from_id} para {to_id}")
logging.error(f"TokenService: VIOLAÇÃO - {erro}")
```

### REGRA CRÍTICA #14: HISTÓRICO COMPLETO
- Manter registro de avaliações, contestações e decisões
- Códigos únicos permitem rastreamento completo
- **Nunca** deletar registros financeiros

---

## 🚫 CÓDIGOS PROIBIDOS - EXEMPLOS

### ❌ CRIAÇÃO IRREGULAR DE TOKENS:
```python
# PROIBIDO - Cria tokens do nada
carteira.saldo += quantidade
db.session.commit()

# PROIBIDO - Add tokens sem origem
TokenService.add_tokens(user_id, quantidade, "Crédito manual")
```

### ❌ GARANTIA INCORRETA:
```python
# PROIBIDO - Credita antes de bloquear
TokenService.add_tokens(prestador_id, garantia)  # Cria tokens extras!
TokenService.debit_tokens_guarantee(prestador_id, garantia)
```

### ❌ VALIDAÇÃO IGNORADA:
```python
# PROIBIDO - Pular validações
carteira.saldo += quantidade  # Sem verificar origem!
```

---

## ✅ CÓDIGOS CORRETOS - EXEMPLOS

### ✅ VENDA OFICIAL DE TOKENS:
```python
# Usar sempre a função oficial
sucesso, msg = TokenService.sell_tokens_to_user(
    user_id=cliente_id,
    quantidade=valor,
    descricao="Venda oficial de tokens"
)
```

### ✅ TRANSFERÊNCIA ENTRE USUÁRIOS:
```python
# Usar função com validações
sucesso, msg = TokenService.transfer_tokens(
    from_user_id=remetente,
    to_user_id=destinatario,
    quantidade=valor,
    descricao="Transferência entre usuários"
)
```

### ✅ GARANTIA DE PRESTADOR:
```python
# Usar função específica que debita admin e bloqueia prestador
sucesso, valor_bloqueado = TokenService.debit_tokens_guarantee(
    prestador_id=prestador_id,
    quantidade=valor_garantia,
    ordem_id=ordem_id
)
```

---

## 🔍 CHECKLIST ANTES DE COMMIT

**Antes de fazer qualquer modificação que envolva tokens, verificar:**

- [ ] A operação tem origem válida identificada?
- [ ] Está usando as funções de validação apropriadas?
- [ ] Tokens não estão sendo criados "do nada"?
- [ ] Cálculos usam `Decimal` para precisão?
- [ ] Logging adequado está implementado?
- [ ] Códigos únicos estão sendo gerados?
- [ ] Regras de papel de usuário são respeitadas?
- [ ] Estados de ordem seguem fluxo válido?

---

## 📞 EM CASO DE DÚVIDA

**SEMPRE consultar este arquivo antes de:**
- Modificar funções do `TokenService`
- Criar novas operações financeiras
- Alterar lógica de garantias
- Implementar novas validações

**Se uma operação não está listada aqui como permitida, considere-a PROIBIDA até validação.**

---

*Este documento deve ser atualizado sempre que novas regras críticas forem estabelecidas.*