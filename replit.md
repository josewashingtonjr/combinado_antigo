# Overview

Combinado is a payment guarantee platform providing an escrow service for transactions between service providers (e.g., manicurists, electricians, freelancers) and clients. It secures payments via smart contracts, ensuring protection for both parties. The platform generates unique service order links sent to clients via WhatsApp or Telegram, offering a mobile-first experience for contract acceptance and management. Its vision is to formalize and secure transactions for service providers and ensure quality for clients, with ambitions for future blockchain integration.

# User Preferences

Preferred communication style: Simple, everyday language.

# System Architecture

## Frontend Architecture
The application utilizes a server-side rendered architecture with Flask and Jinja2 templates. It employs Bootstrap 5 for responsive design, Font Awesome for iconography, and custom CSS for styling. The frontend is modular, using a base template extended by role-specific pages (admin, service provider, client). JavaScript handles form validation, animations, AJAX, and mobile optimizations.

## Backend Architecture
The backend is built with Flask following an MVC pattern. It separates concerns into `app.py` (initialization), `routes.py` (routing), `models.py` (data models), and `database.py` (database abstraction). The system includes a role-based access control (RBAC) system for admin, prestador (service provider), and cliente (client) users, with session management for authentication and state.

## Data Storage Solutions
The primary database is MySQL, configured via environment variables. A custom abstraction layer manages connection pooling and query execution. Key entities include users with role-based permissions, service orders, transactions, and system configurations.

## Authentication and Authorization
Authentication uses Flask sessions with Werkzeug for password hashing. Separate flows exist for regular users and administrators. RBAC middleware controls access to platform sections, and session management stores user identity and role.

## Technical Implementations & Features
- **Modernized Interface**: Custom CSS, responsive design, and professional UI.
- **JavaScript Functionality**: Real-time validation, automatic formatting (phone, currency), and animations.
- **Notification System**: Automatic email notifications for transaction stages.
- **Enhanced Security**: Data validation, input sanitization, basic rate limiting, and security headers.
- **User Experience**: Role-specific navigation, visual feedback, and clear messaging.
- **Automated Escrow**: Smart contract system for automated escrow with milestones.
- **API Configuration Area**: Admin interface for configuring external APIs (WhatsApp, Telegram, Blockchain).
- **Automated Messaging**: WhatsApp Business integration for formatted messages.
- **Payment Processing**: Automated token purchase and locking upon order acceptance.
- **Fee Distribution**: Platform fees automatically credited to an administrative wallet.
- **Configurable System**: Adjustable guarantee blocking rates and standardized monetary formatting.
- **Role Segregation**: Absolute separation between Admin users and common users, with a dedicated `ADMIN-MASTER-WALLET` for financial operations.
- **Traceability**: Complete system traceability with unique codes for auditing financial transactions.
- **Digital Wallet**: Unified `Wallet Digital` system handling all token-related functions (transfers, blocks, emissions, audits), replacing older token management.
- **Design System**: Comprehensive color palette, standardized buttons, consistent dashboard layouts, and modular CSS.
- **Session Management**: Automatic session timeout after 30 minutes of inactivity with middleware for activity verification.

# External Dependencies

## Core Framework Dependencies
- **Flask**: Web framework.
- **Flask-CORS**: Cross-origin resource sharing.
- **Werkzeug**: WSGI utilities and security.

## Database Dependencies
- **mysql-connector-python**: MySQL driver.

## Frontend Dependencies
- **Bootstrap 5**: CSS framework.
- **Font Awesome 6**: Icon library.
- **Custom CSS/JS**: Platform-specific styling and interactivity.

## Communication Integrations
- **WhatsApp**: For sending service order links and automated messages.
- **Telegram**: Alternative messaging platform for notifications.

## Infrastructure Dependencies
- **ProxyFix**: Werkzeug middleware for reverse proxy headers.

# Recent Changes

## Setembro 2025 - Versão 1.8 (Correção de Discrepâncias e Menu Admin)
- **PROBLEMA REDIRECIONAMENTO**: Usuários vindos de links de ordem eram direcionados incorretamente após login
- **CORREÇÃO LOGIN**: Adicionada verificação de redirect_after_login para direcionar para aba cliente
- **AUDITORIA MELHORADA**: Sistema de correção seletiva implementado com filtragem de tokens admin legítimos
- **MENU ADMIN CORRIGIDO**: Menu lateral em telas menores agora funciona corretamente com z-index e pointer-events otimizados
- **MÉTODO MINT TOKENS**: Implementado WalletService.mint_tokens() para evitar discrepâncias futuras
- **REGRA CRÍTICA**: NUNCA usar UPDATE direto nas carteiras - SEMPRE usar WalletService.mint_tokens()

## Setembro 2025 - Versão 1.7 (Correção Crítica de Race Condition)
- **VULNERABILIDADE CRÍTICA DETECTADA**: Compra simultânea de tokens criava tokens fantasma
- **TESTE DE CONCORRÊNCIA CRIADO**: test_race_condition.py prova a vulnerabilidade
- **CORREÇÃO ATÔMICA IMPLEMENTADA**: UPDATE condicional com verificação de saldo em SQL
- **INTEGRIDADE GARANTIDA**: Sistema agora protegido contra race conditions
- **PROVA DE CORREÇÃO**: Teste confirma que apenas 1 usuário consegue comprar quando há saldo insuficiente