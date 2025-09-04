# Overview

Combinado is a payment guarantee platform designed to bring security and formality to transactions between service providers and clients. The system operates as an escrow service where clients secure payments for services through smart contracts, ensuring both parties are protected throughout the transaction process. The platform primarily targets service providers like manicurists, electricians, plumbers, and freelancers who need payment security, along with clients who want quality assurance before releasing payments.

The system generates unique links for service orders that are sent directly to clients via WhatsApp or Telegram, creating a seamless mobile-first experience for contract acceptance and management.

# User Preferences

Preferred communication style: Simple, everyday language.

# System Architecture

## Frontend Architecture
The application uses a traditional server-side rendered architecture built with Flask and Jinja2 templates. The frontend employs Bootstrap 5 for responsive design, Font Awesome for icons, and custom CSS for platform-specific styling. The templates follow a modular approach with a base template that provides common navigation and layout structure extended by specialized pages for different user roles (admin, service provider, client).

JavaScript functionality is handled through a main.js file that provides form validation, animations, AJAX handlers, and mobile optimizations. The interface supports multiple user types with role-specific dashboards and functionality.

## Backend Architecture
The backend is built on Flask with a traditional MVC pattern. The application separates concerns through distinct modules:
- `app.py`: Flask application initialization and configuration
- `routes.py`: URL routing and view controllers
- `models.py`: Data models with ORM-like behavior using plain Python classes
- `database.py`: Database abstraction layer with connection management

The system implements a role-based access control system supporting three user types: admin, prestador (service provider), and cliente (client). Session management handles authentication and user state across requests.

## Data Storage Solutions
The application uses MySQL as the primary database, configured through environment variables for flexibility across development and production environments. The database layer implements a custom abstraction class that handles connection pooling, query execution, and error handling.

Key data entities include:
- User management with role-based permissions
- Service orders (OrdemServico) that represent contracts between parties
- Transactions for financial tracking
- System configurations for platform settings
- Admin users with elevated permissions

## Authentication and Authorization
Authentication is handled through Flask sessions with password hashing using Werkzeug's security utilities. The system maintains separate authentication flows for regular users and administrators. User roles determine access to different sections of the platform, with middleware checking permissions before rendering role-specific content.

Session management stores user identity, role, and basic profile information to minimize database queries during navigation.

## External Dependencies

### Core Framework Dependencies
- **Flask**: Web framework providing routing, templating, and session management
- **Flask-CORS**: Cross-origin resource sharing for API endpoints
- **Werkzeug**: WSGI utilities and security functions including password hashing

### Database Dependencies
- **mysql-connector-python**: Official MySQL driver for database connectivity

### Frontend Dependencies
- **Bootstrap 5**: CSS framework for responsive design and UI components
- **Font Awesome 6**: Icon library for consistent visual elements
- **Custom CSS/JS**: Platform-specific styling and interactive functionality

### Communication Integrations
The system is designed to integrate with messaging platforms for order link distribution:
- **WhatsApp**: For sending service order links to clients
- **Telegram**: Alternative messaging platform for order notifications

### Infrastructure Dependencies
- **ProxyFix**: Werkzeug middleware for handling reverse proxy headers in production deployments

The application is structured to support future integrations with blockchain technology for smart contract functionality and payment processing systems, as indicated in the product requirements document.

# Quality Control Process

## Verificação Sistemática
O projeto agora possui um sistema rigoroso de controle de qualidade com:
- **PROJECT_CHECKLIST.md**: Lista completa de todas as funcionalidades com status
- **SYSTEM_VERIFICATION_REPORT.md**: Relatório detalhado de verificação do sistema
- **Processo de Teste**: Verificação automática antes de cada mudança significativa

## Regras de Desenvolvimento
1. **Antes de modificar**: Sempre consultar o checklist e verificar dependências
2. **Após modificar**: Atualizar checklist e executar verificação completa
3. **Registro obrigatório**: Toda mudança deve ser documentada com:
   - O que foi modificado
   - Por que foi modificado
   - Como foi implementado
   - Testes realizados
   - Impacto em outras funcionalidades

# Recent Changes

## Agosto 2025 - Versão 0.3 (Melhorias Substanciais)
- **Interface Modernizada**: CSS customizado com animações, responsividade mobile e design profissional
- **Funcionalidades JavaScript**: Validação em tempo real, formatação automática de telefone e moeda, animações suaves
- **Sistema de Notificações**: Email automático para clientes e prestadores em cada etapa do processo
- **Segurança Aprimorada**: Validação de dados, sanitização de input, rate limiting básico e headers de segurança
- **Templates Completos**: Todas as páginas em português com interface intuitiva para usuários não-técnicos
- **Experiência do Usuário**: Navegação específica por tipo de usuário, feedback visual e mensagens claras
- **Migração para PostgreSQL**: Sistema atualizado para usar PostgreSQL em vez de MySQL para melhor compatibilidade

## Agosto 2025 - Versão 0.4 (Integrações e Contratos Inteligentes)
- **Integração WhatsApp Business**: Serviço completo de envio automático de mensagens formatadas
- **Sistema de Contratos Inteligentes**: Implementação de escrow automatizado com milestones
- **Área de Configuração de APIs**: Interface administrativa para configurar WhatsApp, Telegram e Blockchain
- **Testes de Integração**: Botões de teste para validar conexões com APIs externas
- **Notificações Automáticas**: Mensagens em tempo real para todas as etapas do processo
- **Sistema de Penalidades**: Cálculo automático de penalidades por cancelamento

## Agosto 2025 - Versão 0.6 (Sistema de Confirmação e Mediação)
- **NOVA REGRA CRÍTICA**: Prestador só recebe tokens após confirmação do cliente
- **Sistema de Avaliação**: Cliente avalia serviço (nota 1-5 + comentários) antes da liberação dos tokens
- **Sistema de Contestação**: Cliente pode contestar serviços com motivo detalhado
- **Mediação Administrativa**: Admin pode resolver disputas decidindo a favor do prestador ou cliente
- **Novos Status de Ordem**: 'aguardando_confirmacao_cliente', 'contestado', 'em_mediacao'
- **Proteção Financeira**: Tokens ficam bloqueados até resolução definitiva do serviço
- **Histórico Completo**: Registro de todas avaliações, contestações e decisões administrativas

## Agosto 2025 - Versão 0.7 (Segurança e Timeout de Sessão)
- **Sistema de Timeout Automático**: Sessões expiram após 30 minutos de inatividade
- **Middleware de Segurança**: Verificação automática de atividade em todas as requisições
- **Logout Automático**: Usuários e administradores são deslogados automaticamente por inatividade
- **Timestamps de Atividade**: Rastreamento preciso da última atividade de cada sessão
- **Proteção de Sessão**: Sessões permanentes com renovação automática em atividade
- **Mensagens Informativas**: Usuários são informados sobre expiração de sessão

## Agosto 2025 - Versão 0.8 (Fluxo de Convites Simplificado e Distribuição de Taxas)
- **Link Simplificado**: Removida taxa da plataforma dos termos, apenas botões aceitar/recusar
- **Cadastro Direcionado**: Cliente se registra via link sem opção de escolher papel prestador
- **Fluxo Automatizado de Tokens**: Compra automática e bloqueio de tokens ao aceitar ordem
- **Distribuição de Taxas**: Taxas da plataforma são automaticamente creditadas na carteira administrativa
- **Sistema de Penalidades para Admin**: Penalidades cobradas de prestadores vão para carteira admin
- **Transações de Venda de Tokens**: Admin vende tokens para clientes via sistema automatizado
- **Página de Aceitação**: Nova página pós-cadastro com instruções de compra de tokens
- **Status "Rejeitado"**: Novo status para ordens recusadas pelo cliente via link

## Setembro 2025 - Versão 0.9 (Sistema Configurável)
- **Nova Configuração de Bloqueio**: Taxa específica para bloqueio de garantia do prestador independente de outras taxas
- **Formatação Monetária Padronizada**: Todos os valores exibem 2 casas decimais em todo o sistema
- **Rodapé Melhorado**: Copyright visível com informações de contato e versão dinâmica do sistema
- **Versão Dinâmica**: Sistema exibe versão atual automaticamente em todas as páginas
- **Interface Administrativa Aprimorada**: Controle direto do percentual de bloqueio de garantia
- **JavaScript Otimizado**: Atualização em tempo real dos valores quando admin altera configurações

## Setembro 2025 - Versão 1.0 (Sistema Completo)
- **BUG CRÍTICO DE DUPLICAÇÃO ELIMINADO**: Corrigido problema de saldo incorreto e criação indevida de tokens
- **SISTEMA DE RASTREABILIDADE COMPLETO**: Implementado rastreamento total com códigos únicos para auditoria
- **REGRAS RIGOROSAS DE AQUISIÇÃO**: Sistema valida que tokens só podem ser obtidos via compra oficial
- **ARQUIVO DE REGRAS CRIADO**: Documento REGRAS_DO_SISTEMA.md estabelecido como guia obrigatório
- **PRECISÃO MONETÁRIA IMPLEMENTADA**: Regra de 2 casas decimais obrigatórias para paridade 1:1 com Real
- **POP-UP INTELIGENTE**: Adicionado checkbox "Não mostrar novamente" no pop-up de boas-vindas
- **BANCO LIMPO**: Sistema resetado mantendo apenas administrador para novos testes e demonstrações
- **INTEGRIDADE FINANCEIRA TOTAL**: Sistema de auditoria detecta inconsistências e garante rastreabilidade completa

## Setembro 2025 - Versão 1.1 (Migração Completa para Wallet Digital)
- **ELIMINAÇÃO DO SISTEMA DUPLO**: Removido conflito entre CarteiraToken e Wallet Digital
- **MIGRAÇÃO TOTAL PARA WALLET DIGITAL**: Todas as funções de TokenService agora usam WalletService
- **UNIFICAÇÃO DE CARTEIRAS**: Sistema usa apenas Wallet Digital com arquitetura blockchain
- **CORREÇÃO DE INCONSISTÊNCIAS**: Eliminados erros de compra de tokens por sistema duplo
- **ATUALIZAÇÃO DE INTERFACES**: Dashboard administrativo e todas as interfaces usam Wallet Digital
- **COMPATIBILIDADE MANTIDA**: Tabela CarteiraToken mantida apenas para compatibilidade de banco
- **FUNCIONALIDADES MIGRADAS**: Transferências, bloqueios, emissões e auditorias usando Wallet Digital

## Setembro 2025 - Versão 1.2 (Design System Completo)
- **PALETA DE CORES OFICIAL**: Sistema de cores completo com 10 tons para cada cor
- **BOTÕES PADRONIZADOS**: Todos os botões com tamanhos consistentes (sm: 32px, md: 40px, lg: 48px)
- **CORREÇÃO DE TEXTO CORTADO**: Botões agora expandem para acomodar texto longo
- **DASHBOARDS UNIFICADOS**: Cards, grids e tabelas com design consistente
- **CSS MODULAR**: Separação em arquivos específicos (color-palette, buttons-fixed, dashboard-standard)
- **CHECKLISTS CRIADOS**: 5 checklists completos (Design, Desenvolvimento, Testes, Qualidade, Cores)
- **RESPONSIVIDADE MELHORADA**: Breakpoints padronizados e comportamento mobile-first
- **DOCUMENTAÇÃO DE DESIGN**: Guia visual completo da paleta de cores com exemplos práticos

## Setembro 2025 - Versão 1.3 (Sistema de Análise de Impacto)
- **CHECKLIST DE IMPACTO CRIADO**: Análise obrigatória antes de qualquer mudança
- **PREVENÇÃO DE TOKENS FANTASMA**: Verificação sistemática para evitar tokens sem respaldo
- **VALIDAÇÃO DE NULL**: Correção em templates para prevenir erros com datas nulas
- **ANÁLISE DE RISCO DOCUMENTADA**: Template padrão para avaliar impacto de mudanças
- **REGRAS DE INTEGRIDADE**: Verificações obrigatórias de integridade financeira e referencial
- **PROTOCOLO DE EMERGÊNCIA**: Ações imediatas em caso de detecção de problemas
- **MÉTRICAS DE QUALIDADE**: KPIs para monitorar saúde do sistema
- **PRINCÍPIOS DE PROTEÇÃO**: 5 princípios fundamentais para mudanças seguras

## Setembro 2025 - Versão 1.4 (Correção de CSS e Checklist Atualizado)
- **CORREÇÃO DE CSS CRÍTICA**: Resolvido conflito entre modern-design.css e dashboard-standard.css
- **DASHBOARDS RESTAURADAS**: Visual moderno funcionando em cliente e prestador
- **CHECKLIST DE DESIGN MELHORADO**: Adicionada seção crítica sobre ordem de carregamento de CSS
- **REGRA DE CSS ESTABELECIDA**: Sempre verificar conflitos de CSS antes de adicionar novos estilos
- **PRIORIDADE DE CARREGAMENTO**: Extra_css deve vir APÓS CSS padrões no base.html

## Setembro 2025 - Versão 1.5 (Correção Wallet Admin e Checklist de Limpeza)
- **BUG WALLET ADMIN CORRIGIDO**: Saldo do admin agora busca de ADMIN-MASTER-WALLET
- **CHECKLIST DE LIMPEZA CRIADO**: Seção sobre limpeza segura de banco de dados
- **REGRA CRÍTICA ESTABELECIDA**: Sempre recriar wallet admin após limpar banco
- **PROCEDIMENTO DOCUMENTADO**: SQL e passos para restaurar wallet administrativa
- **PREVENÇÃO IMPLEMENTADA**: Código agora cria wallet admin automaticamente se não existir