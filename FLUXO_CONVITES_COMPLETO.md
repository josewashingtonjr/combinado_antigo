# 📨 FLUXO COMPLETO DE CONVITES - SISTEMA COMBINADO
## Documentação Oficial da Lógica de Convites Cliente → Prestador

---

## 🎯 **FLUXO ESPERADO PELO USUÁRIO (Leiliane)**

### **PASSO 1: Cliente Cria Convite**
- Cliente acessa área do cliente
- Clica em "Criar Convite"
- Preenche: email do prestador, descrição do serviço, valor esperado (opcional), data esperada (opcional)
- Sistema valida se prestador existe e tem perfil adequado
- Sistema gera código único (ex: ABC12345)
- Convite fica com status 'ativo' e expira em 7 dias

### **PASSO 2: Envio do Link**
- Cliente recebe link: `https://dominio.com/convite/ABC12345`
- Cliente envia link para prestador via WhatsApp/Telegram/email

### **PASSO 3: Prestador Abre o Link**
- Prestador acessa o link público
- Vê detalhes: descrição, valor estimado, data, nome do cliente
- Tem duas opções: **ACEITAR** ou **RECUSAR**

### **PASSO 4A: Se RECUSAR**
- Status do convite muda para 'recusado'
- Cliente vê "Convite Recusado" na sua área
- Fim do fluxo

### **PASSO 4B: Se ACEITAR**
- Sistema verifica se prestador está logado
- Se não: redireciona para login/cadastro
- Se sim: prossegue para próximo passo

### **PASSO 5: Login/Cadastro Obrigatório**
- Prestador faz login ou se cadastra
- Sistema associa conta do prestador ao convite
- Convite fica vinculado ao prestador_cadastrado_id

### **PASSO 6: Prestador Revisa Informações**
- Prestador vê convite na sua área com detalhes
- **PODE ALTERAR:** descrição, valor, data de execução
- Sistema calcula se prestador tem tokens suficientes para garantia
- **Se não tiver saldo:** sugere compra de tokens
- **Se tiver saldo:** pode prosseguir

### **PASSO 7: Validação de Valor**
- **Se convite não tinha valor:** prestador OBRIGATORIAMENTE deve definir valor
- **Se tinha valor:** prestador pode manter ou alterar
- **REGRA:** Ordem de serviço NÃO pode ser criada sem valor

### **PASSO 8: Geração da Ordem**
- Prestador confirma e aceita convite
- Sistema automaticamente cria OrdemServico com status 'pendente_aceitacao'
- Ordem é pré-preenchida com dados do convite (modificados ou não)
- Convite muda status para 'usado'
- used_at é registrado
- ordem_gerada_id é vinculado

### **PASSO 9: Cliente Notificado**
- Cliente vê "Convite Aceito" na sua área
- Cliente pode acessar a ordem gerada diretamente
- Ordem aparece como "Aguardando Aceitação" para o cliente

### **PASSO 10: Fluxo Normal da Ordem**
- A partir daqui segue fluxo normal de OrdemServico
- Cliente aceita → tokens bloqueados → serviço executado → finalização

---

## 🔍 **ANÁLISE DO STATUS ATUAL (Como está implementado)**

### ✅ **O QUE ESTÁ CORRETO:**
1. **Cliente cria convite** - ✅ Funciona (route: `/cliente/criar_convite`)
2. **Código único gerado** - ✅ Funciona (8 caracteres alfanuméricos)
3. **Link público** - ✅ Funciona (route: `/convite/<codigo>`)
4. **Validação de expiração** - ✅ Funciona (7 dias)
5. **Associação ao prestador** - ✅ Funciona (prestador_cadastrado_id)
6. **Geração de ordem** - ✅ Funciona (route: `/confirmar_ordem_convite`)

### ❌ **O QUE ESTÁ FALTANDO/QUEBRADO:**

#### **1. FALTA ROTA PARA RECUSAR CONVITE**
```python
# FALTANDO: Route para recusar convite
@app.route('/recusar_convite/<codigo>', methods=['POST'])
def recusar_convite(codigo):
    # Atualizar status para 'recusado'
    # Notificar cliente
```

#### **2. FALTA VALIDAÇÃO DE SALDO DO PRESTADOR**
- Não verifica se prestador tem tokens para garantia
- Não sugere compra de tokens quando insuficiente

#### **3. FALTA ATUALIZAÇÃO DE STATUS NO ACEITE**
```python
# FALTANDO: Atualizar convite quando prestador aceita
convite.status = 'usado'
convite.used_at = datetime.now()
convite.prestador_cadastrado_id = user.id
```

#### **4. FALTA LINK DIRETO PRESTADOR → ORDEM**
- Após aceitar convite, prestador deveria ir direto para página de confirmação
- Não para área geral do prestador

#### **5. PROBLEMA NA ROTA `/convite/<codigo>`**
- Erro 500 nos testes automáticos
- Provavelmente template não encontrado ou erro no código

---

## 🛠️ **CORREÇÕES NECESSÁRIAS**

### **PRIORIDADE ALTA - CORRIGIR IMEDIATAMENTE:**

1. **Corrigir erro 500 na rota `/convite/<codigo>`**
2. **Implementar rota de recusa de convite**  
3. **Adicionar validação de saldo do prestador**
4. **Atualizar status do convite no aceite**

### **PRIORIDADE MÉDIA:**
5. **Melhorar fluxo de redirecionamento após aceite**
6. **Adicionar notificações para cliente sobre status**
7. **Implementar sugestão de compra de tokens**

---

## 📋 **CHECKLIST DE VALIDAÇÃO COMPLETA**

### **Teste Manual Obrigatório:**
- [ ] Cliente consegue criar convite
- [ ] Link público funciona (sem erro 500)
- [ ] Prestador consegue ver detalhes do convite
- [ ] Botão "Aceitar" funciona
- [ ] Botão "Recusar" funciona
- [ ] Login/cadastro forçado após aceite
- [ ] Prestador consegue modificar informações
- [ ] Sistema valida saldo para garantia
- [ ] Ordem é criada automaticamente
- [ ] Cliente vê convite como "Aceito"
- [ ] Status do convite é atualizado corretamente

### **Teste de Integração:**
- [ ] Fluxo completo cliente → prestador → ordem funciona
- [ ] Dados do convite são transferidos para ordem
- [ ] Sistema de garantias funciona com convites
- [ ] Notificações são enviadas adequadamente

---

## 🚨 **REGRAS DE NEGÓCIO CRÍTICAS**

1. **NUNCA criar ordem sem valor definido**
2. **SEMPRE validar saldo do prestador antes de aceitar**
3. **SEMPRE atualizar status do convite ao aceitar/recusar**
4. **NUNCA permitir aceite de convite expirado**
5. **SEMPRE associar convite ao prestador após login**

---

**Data de criação:** Setembro 2025  
**Responsável:** Leiliane - Product Owner  
**Status:** DOCUMENTAÇÃO OFICIAL - NUNCA ESQUECER  
**Próxima revisão:** Após correções implementadas

---

**⚠️ AVISO:** Esta documentação define o fluxo CORRETO esperado pelo usuário. Qualquer mudança deve ser aprovada e documentada aqui para evitar quebra da lógica de negócio.