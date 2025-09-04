# REGRAS CRÍTICAS DO SISTEMA COMBINADO

## ⚠️ CONSULTE ESTE ARQUIVO ANTES DE QUALQUER MODIFICAÇÃO ⚠️

Este documento contém as regras fundamentais que **DEVEM** ser respeitadas em todas as modificações do sistema. Violações dessas regras podem comprometer a integridade financeira e segurança da plataforma.

---

## 🔒 REGRAS DE TOKENS E TRANSAÇÕES FINANCEIRAS

### REGRA CRÍTICA IMPLEMENTADA: SEPARAÇÃO SALDO LIVRE x SALDO GARANTIA

**⚠️ CORREÇÃO CRÍTICA PDR v2 - Seção 7 IMPLEMENTADA:**

#### 1. ACEITAÇÃO DE ORDEM
- Cliente **BLOQUEIA** valor total do serviço do seu **saldo livre** para **saldo garantia**
- Prestador **BLOQUEIA** valor da garantia do seu **saldo livre** para **saldo garantia**

#### 2. FINALIZAÇÃO DE ORDEM (CORREÇÃO CRÍTICA IMPLEMENTADA)
- ✅ **Pagamento do serviço**: `saldo garantia` do cliente → `saldo livre` do prestador
- ✅ **Taxa da plataforma**: `saldo garantia` do cliente → `saldo livre` do admin
- ✅ **Garantia do prestador**: `saldo garantia` → `saldo livre` (liberação)

#### 3. FUNÇÕES IMPLEMENTADAS

**TokenService.transfer_tokens_from_guarantee()**
- **NOVA FUNÇÃO PDR v2**: Move tokens DA GARANTIA de um usuário para saldo livre de outro
- **USO**: Pagamentos finais de serviços (cliente paga prestador via escrow)
- **VALIDAÇÃO**: Verifica saldo em garantia antes de debitar

**TokenService.transfer_tokens()**
- **USO**: Transferências normais entre saldos livres
- **❌ NÃO USAR**: Para pagamentos finais de serviços

#### 4. VALIDAÇÕES IMPLEMENTADAS

**TokenService.validate_guarantee_balance()**
- Verifica se usuário tem saldo suficiente em garantia
- Retorna detalhes completos do saldo para auditoria

**TokenService.validate_available_balance()**
- Verifica se usuário tem saldo suficiente livre
- Evita bloqueios indevidos

#### 5. ERRO CORRIGIDO
❌ **ANTES**: `transfer_tokens()` debitava saldo livre para pagamentos finais
✅ **AGORA**: `transfer_tokens_from_guarantee()` debita saldo garantia

### REGRA CRÍTICA #0: SEPARAÇÃO ABSOLUTA ADMIN vs USUÁRIOS
**🔴 REGRA FUNDAMENTAL**: Admin NÃO É e NUNCA SERÁ um usuário comum

**ARQUITETURA OBRIGATÓRIA:**
1. **AdminUser** → Tabela separada para login e controle administrativo
2. **ADMIN-MASTER-WALLET** → Carteira única para todo o sistema financeiro admin
3. **User** → Tabela apenas para clientes e prestadores

**❌ PROIBIDO:**
- Criar usuário comum para admin
- Admin ter perfil de cliente ou prestador
- Misturar credenciais de admin com usuários
- Admin participar de ordens de serviço como cliente/prestador

**✅ CORRETO:**
- Admin gerencia o sistema via dashboard administrativa
- Todas as taxas vão para ADMIN-MASTER-WALLET
- Admin vende/recompra tokens via wallet master
- Segregação total entre administração e usuários

**IMPLEMENTAÇÃO:**
```python
# ❌ ERRADO - NUNCA FAZER:
admin_user = User.query.filter_by(email=admin.email).first()
if not admin_user:
    admin_user = User(email=admin.email, ...)  # PROIBIDO!

# ✅ CORRETO - SEMPRE FAZER:
admin_wallet = Wallet.query.filter_by(wallet_address='ADMIN-MASTER-WALLET').first()
# Usar diretamente a wallet master para operações administrativas
```

### REGRA CRÍTICA #1: PROTEÇÃO CONTRA RACE CONDITION
**🔒 VULNERABILIDADE CRÍTICA CORRIGIDA**: Compra simultânea de tokens

**❌ PROBLEMA ANTERIOR:**
- 2 usuários comprando tokens ao mesmo tempo
- Verificação de saldo separada do débito
- Race condition criava tokens fantasma

**✅ SOLUÇÃO IMPLEMENTADA:**
```python
# UPDATE atômico com verificação condicional
result = db.session.execute(
    db.text("""
        UPDATE wallets 
        SET balance_available = balance_available - :amount
        WHERE id = :from_wallet_id 
        AND balance_available >= :amount
        RETURNING balance_available, wallet_address
    """)
)

if not result.fetchone():  # Se não atualizou = saldo insuficiente
    return False, "Saldo insuficiente. Operação cancelada atomicamente."
```

**🔍 TESTE REALIZADO:**
- Admin: 1.000 TC
- User1 pediu: 600 TC → ✅ Sucesso
- User2 pediu: 600 TC → ❌ Bloqueado
- Result: 400 + 600 + 0 = 1.000 TC (integridade mantida)

**📋 CHECKLIST OBRIGATÓRIO PARA OPERAÇÕES FINANCEIRAS:**
```
ANTES DE IMPLEMENTAR QUALQUER OPERAÇÃO COM TOKENS:

🔒 CONCORRÊNCIA:
[ ] Verificação + Débito são SEPARADAS? → PROIBIDO!
[ ] Usa UPDATE atômico com WHERE balance >= amount?
[ ] Testa 2+ usuários fazendo operação simultânea?
[ ] Valida integridade total do sistema pós-operação?

🧪 TESTES OBRIGATÓRIOS:
[ ] Teste de threads simultâneas (race condition)  
[ ] Teste de rollback em falhas
[ ] Teste de integridade (soma antes = depois)
[ ] Teste de performance (não trava sistema)
```

### REGRA CRÍTICA #2: CIRCULAÇÃO DE TOKENS (COMO CRIPTOMOEDA)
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