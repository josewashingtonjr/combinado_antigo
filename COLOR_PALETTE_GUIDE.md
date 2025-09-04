# 🎨 GUIA VISUAL DA PALETA DE CORES - SISTEMA COMBINADO

---

## 🔵 CORES PRIMÁRIAS
**Uso:** Elementos principais, CTAs, links importantes

| Cor | Hex | Uso |
|-----|-----|-----|
| Primary-50 | `#eef2ff` | Backgrounds sutis |
| Primary-100 | `#e0e7ff` | Hover backgrounds |
| Primary-200 | `#c7d2fe` | Bordas leves |
| Primary-300 | `#a5b4fc` | Bordas médias |
| Primary-400 | `#818cf8` | Estados hover |
| **Primary-500** | **`#6366f1`** | **COR PRINCIPAL** |
| Primary-600 | `#4f46e5` | Hover de botões |
| Primary-700 | `#4338ca` | Active states |
| Primary-800 | `#3730a3` | Textos escuros |
| Primary-900 | `#312e81` | Textos muito escuros |

---

## 💜 CORES SECUNDÁRIAS  
**Uso:** Elementos de destaque, badges especiais

| Cor | Hex | Uso |
|-----|-----|-----|
| Secondary-50 | `#fdf4ff` | Backgrounds sutis |
| Secondary-100 | `#fae8ff` | Tags leves |
| Secondary-200 | `#f5d0fe` | Bordas decorativas |
| Secondary-400 | `#e879f9` | Destaques |
| **Secondary-500** | **`#d946ef`** | **COR SECUNDÁRIA** |
| Secondary-600 | `#c026d3` | Hover secundário |
| Secondary-700 | `#a21caf` | Active states |

---

## ✅ CORES DE SUCESSO
**Uso:** Confirmações, status positivos, aprovações

| Cor | Hex | Uso |
|-----|-----|-----|
| Success-50 | `#ecfdf5` | Alert backgrounds |
| Success-100 | `#d1fae5` | Badge backgrounds |
| Success-200 | `#a7f3d0` | Bordas de sucesso |
| Success-400 | `#34d399` | Ícones positivos |
| **Success-500** | **`#10b981`** | **SUCESSO PADRÃO** |
| Success-600 | `#059669` | Hover de sucesso |
| Success-700 | `#047857` | Active states |

---

## ⚠️ CORES DE ALERTA
**Uso:** Avisos, atenção necessária, pendências

| Cor | Hex | Uso |
|-----|-----|-----|
| Warning-50 | `#fffbeb` | Alert backgrounds |
| Warning-100 | `#fef3c7` | Badge backgrounds |
| Warning-200 | `#fde68a` | Bordas de alerta |
| Warning-400 | `#fbbf24` | Ícones de alerta |
| **Warning-500** | **`#f59e0b`** | **ALERTA PADRÃO** |
| Warning-600 | `#d97706` | Hover de alerta |
| Warning-700 | `#b45309` | Active states |

---

## 🔴 CORES DE PERIGO
**Uso:** Erros, cancelamentos, ações destrutivas

| Cor | Hex | Uso |
|-----|-----|-----|
| Danger-50 | `#fef2f2` | Alert backgrounds |
| Danger-100 | `#fee2e2` | Badge backgrounds |
| Danger-200 | `#fecaca` | Bordas de erro |
| Danger-400 | `#f87171` | Ícones de erro |
| **Danger-500** | **`#ef4444`** | **PERIGO PADRÃO** |
| Danger-600 | `#dc2626` | Hover de perigo |
| Danger-700 | `#b91c1c` | Active states |

---

## ℹ️ CORES DE INFORMAÇÃO
**Uso:** Informações, dicas, ajuda

| Cor | Hex | Uso |
|-----|-----|-----|
| Info-50 | `#ecfeff` | Alert backgrounds |
| Info-100 | `#cffafe` | Badge backgrounds |
| Info-200 | `#a5f3fc` | Bordas informativas |
| Info-400 | `#22d3ee` | Ícones informativos |
| **Info-500** | **`#06b6d4`** | **INFO PADRÃO** |
| Info-600 | `#0891b2` | Hover de info |
| Info-700 | `#0e7490` | Active states |

---

## ⚫ CORES NEUTRAS
**Uso:** Textos, backgrounds, bordas

| Cor | Hex | Uso |
|-----|-----|-----|
| Gray-50 | `#f9fafb` | Background sutil |
| Gray-100 | `#f3f4f6` | Cards background |
| Gray-200 | `#e5e7eb` | Bordas leves |
| Gray-300 | `#d1d5db` | Bordas padrão |
| Gray-400 | `#9ca3af` | Textos desabilitados |
| **Gray-500** | **`#6b7280`** | **Texto secundário** |
| Gray-600 | `#4b5563` | Texto padrão |
| Gray-700 | `#374151` | Títulos |
| Gray-800 | `#1f2937` | Texto escuro |
| Gray-900 | `#111827` | Texto principal |

---

## 🌈 GRADIENTES OFICIAIS

### Gradiente Principal
```css
background: linear-gradient(135deg, #6366f1, #818cf8);
```

### Gradiente Secundário
```css
background: linear-gradient(135deg, #d946ef, #f0abfc);
```

### Gradiente de Sucesso
```css
background: linear-gradient(135deg, #10b981, #34d399);
```

### Gradiente de Background
```css
background: linear-gradient(135deg, #f5f7fa, #c3cfe2);
```

---

## 📐 REGRAS DE USO

### 1. CONTRASTE
- Texto escuro em fundo claro: Gray-900 (#111827)
- Texto claro em fundo escuro: White (#ffffff)
- Mínimo WCAG AA: 4.5:1 para texto normal

### 2. HIERARQUIA
- Títulos principais: Gray-900
- Subtítulos: Gray-700
- Texto corpo: Gray-600
- Texto secundário: Gray-500
- Texto desabilitado: Gray-400

### 3. ESTADOS
- Default: Cor base (500)
- Hover: Cor escura (600)
- Active: Cor mais escura (700)
- Disabled: Opacity 0.5
- Focus: Border com cor-400

### 4. FEEDBACK
- Sucesso: Success-500
- Erro: Danger-500
- Alerta: Warning-500
- Info: Info-500

---

## 🎯 APLICAÇÃO PRÁTICA

### Botões
```css
.btn-primary { background: #6366f1; }
.btn-primary:hover { background: #4f46e5; }
.btn-primary:active { background: #4338ca; }
```

### Alertas
```css
.alert-success { 
  background: #d1fae5; 
  border: 1px solid #6ee7b7;
  color: #065f46;
}
```

### Cards
```css
.card {
  background: #ffffff;
  border: 1px solid #e5e7eb;
  box-shadow: 0 2px 8px rgba(0,0,0,0.04);
}
```

### Badges
```css
.badge-primary { 
  background: #e0e7ff; 
  color: #3730a3;
}
```

---

## 💡 DICAS DE DESIGN

1. **Use cores primárias com moderação** - Para destacar elementos importantes
2. **Mantenha consistência** - Mesma cor para mesma ação em todo sistema
3. **Respeite a hierarquia** - Cores mais vibrantes para ações principais
4. **Considere acessibilidade** - Sempre teste contraste
5. **Use gradientes sutilmente** - Apenas em elementos especiais

---

## 🔄 MODO ESCURO (FUTURO)

Preparado para implementação futura com inversão automática:
- Backgrounds: Gray-900 → Gray-50
- Textos: Gray-50 → Gray-900
- Cores mantém saturação mas ajustam luminosidade

---

**Última Atualização:** 04/09/2025
**Versão:** 3.0
**Status:** ✅ IMPLEMENTADO