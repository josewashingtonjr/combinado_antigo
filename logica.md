# Lógica Completa do Sistema Combinado

## Visão Geral Arquitetural

O sistema Combinado é uma plataforma de garantia de pagamentos que opera como escrow entre prestadores de serviços e clientes, usando tokens como meio de pagamento e garantia.

## 1. MODELO DE DADOS E RELACIONAMENTOS

### 1.1 Estrutura Principal

```
User (Usuários)
├── id: Chave primária
├── user_type: 'prestador', 'cliente', 'dual'
├── preferred_role: 'prestador', 'cliente'
└── Relacionamentos:
    ├── OrdemServico (como prestador_id)
    ├── OrdemServico (como cliente_id)
    └── CarteiraTokens (wallet)

OrdemServico (Ordens de Serviço)
├── id: Chave primária
├── prestador_id: FK para User
├── cliente_id: FK para User (pode ser NULL inicialmente)
├── status: 'pendente', 'aceito', 'garantido', 'aguardando_confirmacao_cliente', 'finalizado', 'contestado', 'rejeitado'
├── link_id: UUID único para convites
└── Relacionamentos:
    ├── User (prestador)
    ├── User (cliente)
    └── Transacao (histórico financeiro)

CarteiraTokens (Carteira de Tokens)
├── user_id: FK para User
├── saldo: Tokens disponíveis
├── saldo_garantia: Tokens bloqueados
└── Métodos:
    ├── add_tokens()
    ├── remove_tokens()
    ├── block_tokens_guarantee()
    ├── unblock_tokens_guarantee()
```

### 1.2 Problemas Identificados na Arquitetura

**DUPLICAÇÃO**: Múltiplas verificações de saldo espalhadas pelo código
**INCONSISTÊNCIA**: Validações de user_type em várias rotas diferentes
**COMPLEXIDADE**: Lógica de sessão misturada com lógica de negócio

## 2. FLUXOS PRINCIPAIS DO SISTEMA

### 2.1 Fluxo de Criação de Ordem por Convite

```
PRESTADOR                    SISTEMA                     CLIENTE
    │                           │                           │
    ├─ Cria ordem ──────────────▶│                           │
    │  (valor, descrição)        │                           │
    │                           │                           │
    ├─ Gera link único ─────────▶│ OrdemServico.link_id      │
    │                           │ Status: 'pendente'        │
    │                           │                           │
    ├─ Envia link ──────────────▶│                           │
    │  (WhatsApp/Manual)         │                           │
    │                           │                           │
    │                           │ ◀──── Acessa link ────────┤
    │                           │                           │
    │                           │ Página de convite ────────▶│
    │                           │ (detalhes da ordem)       │
    │                           │                           │
    │                           │ ◀──── Aceita/Recusa ──────┤
    │                           │                           │
    │ ◀─── Notificação ──────────│ Status: 'aceito'          │
```

**PROBLEMAS IDENTIFICADOS:**
- **RETRABALHO**: Lógica de validação de saldo repetida em 3 lugares diferentes
- **INCONSISTÊNCIA**: Sessão pode não ter user_type correto para usuários 'dual'
- **COMPLEXIDADE**: Verificação manual de tipos em cada rota

### 2.2 Fluxo de Tokens e Garantias

```
ESTADO INICIAL                ACEITAÇÃO                   FINALIZAÇÃO
    │                           │                           │
User: 150 tokens               │                           │
Saldo: 150                     │                           │
Garantia: 0                    │                           │
    │                           │                           │
    ├─ Aceita ordem R$100 ─────▶│                           │
    │                           │ Block 100 tokens          │
    │                           │ Saldo: 50                 │
    │                           │ Garantia: 100             │
    │                           │                           │
    │                           │ ◀─ Prestador finaliza ────┤
    │                           │ Status: aguardando_conf   │
    │                           │                           │
    │ Confirma serviço ─────────▶│                           │
    │ (nota + comentário)        │ Libera 100 tokens        │
    │                           │ Prestador recebe: 96.5    │
    │                           │ Admin recebe: 3.5 (taxa)  │
```

**PROBLEMAS IDENTIFICADOS:**
- **DUPLICAÇÃO**: Cálculo de taxas repetido em múltiplas funções
- **INCONSISTÊNCIA**: Diferentes formas de validar saldo suficiente
- **COMPLEXIDADE**: Lógica de bloqueio/desbloqueio misturada com validações

### 2.3 Fluxo de Autenticação e Papéis

```
LOGIN                        DETECÇÃO DE PAPEL           REDIRECIONAMENTO
   │                              │                           │
   ├─ User.user_type ────────────▶│                           │
   │  'prestador'                 │ Session: prestador        │
   │  'cliente'                   │ Redireciona ──────────────▶ Dashboard Prestador
   │  'dual'                      │                           │
   │                              │                           │
   │                              │ User.preferred_role ──────▶│
   │                              │ 'cliente'                 │
   │                              │ Redireciona ──────────────▶ Área Cliente
```

**PROBLEMAS IDENTIFICADOS:**
- **INCONSISTÊNCIA**: Algumas rotas verificam session['user_type'], outras user.user_type
- **RETRABALHO**: Lógica de redirecionamento duplicada
- **COMPLEXIDADE**: Mistura de preferred_role com user_type

## 3. ANÁLISE DE PROBLEMAS ESPECÍFICOS

### 3.1 Problema: Verificações de Sessão Inconsistentes

**LOCALIZAÇÃO**: Múltiplas rotas (confirmar_servico, cliente, prestador)

**CÓDIGO PROBLEMÁTICO**:
```python
# Rota A
if 'user_id' not in session or session.get('user_type') != 'cliente':

# Rota B  
if 'user_id' not in session:
    user = User.query.get(session['user_id'])
    if not user.can_be_cliente():

# Rota C
if session.get('current_role') != 'prestador':
```

**SOLUÇÃO PROPOSTA**: Criar decorador unificado
```python
@require_role('cliente')
def rota_cliente():
    pass

@require_role('prestador') 
def rota_prestador():
    pass

@require_role(['cliente', 'prestador'])
def rota_dual():
    pass
```

### 3.2 Problema: Validações de Saldo Duplicadas

**LOCALIZAÇÃO**: process_order_acceptance, confirmar_servico, buy_tokens

**CÓDIGO PROBLEMÁTICO**:
```python
# Local 1
if not cliente.has_sufficient_tokens(valor_servico):
    flash(f'Saldo insuficiente! Você precisa de {valor_servico:.2f}...')

# Local 2  
if cliente.get_saldo_tokens() < valor_servico:
    flash('Erro: tokens bloqueados insuficientes...')

# Local 3
saldo_suficiente = user.get_saldo_tokens() >= ordem.valor|float
```

**SOLUÇÃO PROPOSTA**: Centralizar validações no modelo
```python
class User:
    def validate_transaction(self, amount, transaction_type='payment'):
        """Validação unificada de transações"""
        if transaction_type == 'payment':
            return self.get_saldo_tokens() >= amount
        elif transaction_type == 'guarantee':
            return self.get_saldo_garantia() >= amount
```

### 3.3 Problema: Cálculos de Taxa Espalhados

**LOCALIZAÇÃO**: confirmar_servico, finalizar_servico, process_order_acceptance

**CÓDIGO PROBLEMÁTICO**:
```python
# Local 1
taxa_config = Configuracao.query.filter_by(chave='taxa_transacao').first()
taxa_transacao = float(taxa_config.valor) / 100 if taxa_config else 0.035

# Local 2
taxa_servico_config = Configuracao.query.filter_by(chave='taxa_transacao').first()
taxa_servico = float(taxa_servico_config.valor) / 100 if taxa_servico_config else 0.035
```

**SOLUÇÃO PROPOSTA**: Classe de serviço para cálculos
```python
class TaxCalculator:
    @staticmethod
    def get_transaction_fee():
        config = Configuracao.query.filter_by(chave='taxa_transacao').first()
        return float(config.valor) / 100 if config else 0.035
    
    @staticmethod
    def calculate_fees(amount):
        fee_rate = TaxCalculator.get_transaction_fee()
        return {
            'total': amount,
            'fee': amount * fee_rate,
            'net': amount * (1 - fee_rate)
        }
```

## 4. FLUXO DE ESTADOS DAS ORDENS

```
CRIAÇÃO ──▶ PENDENTE ──▶ ACEITO ──▶ GARANTIDO ──▶ AGUARDANDO_CONFIRMACAO ──▶ FINALIZADO
    │           │           │           │                     │                    │
    │           │           │           │                     ▼                    │
    │           │           │           │               CONTESTADO ──▶ MEDIACAO    │
    │           │           │           │                     │            │       │
    │           │           │           │                     ▼            ▼       │
    │           │           │           │               TOKENS_DEVOLVIDOS  │       │
    │           │           │           │                              RESOLVIDO ──┘
    │           │           │           │
    │           ▼           ▼           ▼
    └──────▶ REJEITADO  CANCELADO  CANCELADO
```

**PROBLEMAS IDENTIFICADOS:**
- **INCONSISTÊNCIA**: Status 'garantido' usado inconsistentemente
- **COMPLEXIDADE**: Transições de estado não validadas
- **RETRABALHO**: Múltiplas verificações de status válido

## 5. ARQUITETURA DE SESSÃO E AUTENTICAÇÃO

### 5.1 Estrutura Atual da Sessão

```python
session = {
    'user_id': 1,
    'user_name': 'João',
    'user_email': 'joao@email.com',
    'user_type': 'dual',           # Problema: pode estar inconsistente
    'current_role': 'cliente',     # Problema: não sempre definido
    'preferred_role': 'cliente',   # Problema: duplicação com BD
    'last_activity': '2025-01-01',
    'accepting_order_id': 10,      # Problema: estado temporário na sessão
    'accepting_order_link': 'abc'  # Problema: dados duplicados
}
```

**PROBLEMAS IDENTIFICADOS:**
- **DUPLICAÇÃO**: preferred_role na sessão E no banco
- **INCONSISTÊNCIA**: current_role nem sempre definido
- **COMPLEXIDADE**: Estados temporários misturados com dados permanentes

### 5.2 Proposta de Melhoria

```python
# Sessão simplificada
session = {
    'user_id': 1,
    'last_activity': '2025-01-01'
}

# Dados derivados do banco em tempo real
class SessionUser:
    def __init__(self, user_id):
        self.user = User.query.get(user_id)
    
    @property
    def current_role(self):
        return self.user.get_current_role()
    
    @property
    def can_access_prestador(self):
        return self.user.can_be_prestador()
```

## 6. PROBLEMAS DE PERFORMANCE E ESCALABILIDADE

### 6.1 Consultas N+1 Identificadas

**PROBLEMA**: Em listagens de ordens
```python
# Para cada ordem, faz nova consulta
for order in orders:
    prestador = order.get_prestador()  # Query individual
    cliente = order.get_cliente()      # Query individual
```

**SOLUÇÃO**: Join/eager loading
```python
orders = OrdemServico.query.options(
    joinedload(OrdemServico.prestador),
    joinedload(OrdemServico.cliente)
).all()
```

### 6.2 Transações Não Atômicas

**PROBLEMA**: Operações de token não atômicas
```python
# Se falhar entre estas operações, fica inconsistente
cliente.remove_tokens(amount)
prestador.add_tokens(amount)
admin.add_tokens(fee)
```

**SOLUÇÃO**: Context manager para transações
```python
with TokenTransaction() as tx:
    tx.transfer(from_user=cliente, to_user=prestador, amount=net_amount)
    tx.transfer(from_user=cliente, to_user=admin, amount=fee)
```

## 7. RECOMENDAÇÕES DE REFATORAÇÃO

### 7.1 Prioridade ALTA - Unificar Autenticação

1. **Criar decorador de autorização unificado**
2. **Simplificar estrutura de sessão**
3. **Centralizar lógica de papéis no modelo User**

### 7.2 Prioridade ALTA - Centralizar Validações Financeiras

1. **Criar classe TokenService para operações de token**
2. **Unificar validações de saldo**
3. **Implementar transações atômicas**

### 7.3 Prioridade MÉDIA - Otimizar Consultas

1. **Implementar eager loading**
2. **Criar cache para configurações**
3. **Otimizar listagens com muitos dados**

### 7.4 Prioridade BAIXA - Melhorar Estrutura

1. **Separar lógica de negócio dos controllers**
2. **Criar services para operações complexas**
3. **Implementar validators dedicados**

## 8. PROPOSTA DE ARQUITETURA MELHORADA

```
Controllers (routes.py)
    │
    ├── AuthDecorators (@require_role)
    │
    ├── Services/
    │   ├── TokenService (operações de token)
    │   ├── OrderService (lógica de ordens)  
    │   ├── TaxCalculator (cálculos)
    │   └── NotificationService (mensagens)
    │
    ├── Validators/
    │   ├── OrderValidator
    │   ├── TokenValidator
    │   └── UserValidator
    │
    └── Models/
        ├── User (dados + validações básicas)
        ├── OrdemServico (dados + estados)
        └── CarteiraTokens (dados + operações)
```

Esta estrutura eliminaria a maioria dos problemas de duplicação e inconsistência identificados, criando um sistema mais manutenível e escalável.