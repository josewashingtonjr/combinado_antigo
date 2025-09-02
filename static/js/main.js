// Combinado Platform - Main JavaScript

(function() {
    'use strict';

    // Initialize application when DOM is loaded
    document.addEventListener('DOMContentLoaded', function() {
        initializeApp();
    });

    function initializeApp() {
        // Initialize all components
        initializeAnimations();
        initializeFormValidation();
        initializeUIComponents();
        initializeAjaxHandlers();
        initializeMobileOptimizations();
        initializeAccessibility();
        initializeWelcomePopup();
        
        console.log('Combinado Platform initialized successfully');
    }

    // === ANIMATIONS ===
    function initializeAnimations() {
        // Add fade-in animation to cards on scroll
        const observerOptions = {
            threshold: 0.1,
            rootMargin: '0px 0px -50px 0px'
        };

        const observer = new IntersectionObserver(function(entries) {
            entries.forEach(function(entry) {
                if (entry.isIntersecting) {
                    entry.target.classList.add('fade-in');
                    observer.unobserve(entry.target);
                }
            });
        }, observerOptions);

        // Observe cards and stat elements
        const animatedElements = document.querySelectorAll('.card, .stat-card, .step-card');
        animatedElements.forEach(function(element) {
            observer.observe(element);
        });
    }

    // === FORM VALIDATION ===
    function initializeFormValidation() {
        // Enhanced form validation
        const forms = document.querySelectorAll('form[data-validate="true"], form');
        
        forms.forEach(function(form) {
            form.addEventListener('submit', function(e) {
                if (!validateForm(form)) {
                    e.preventDefault();
                    e.stopPropagation();
                }
                form.classList.add('was-validated');
            });
        });

        // Real-time validation
        const inputs = document.querySelectorAll('input[required], textarea[required], select[required]');
        inputs.forEach(function(input) {
            input.addEventListener('blur', function() {
                validateField(input);
            });

            input.addEventListener('input', function() {
                clearFieldError(input);
                
                // Format phone numbers on input
                if (input.type === 'tel' || input.name === 'phone' || input.name === 'cliente_phone') {
                    formatPhone(input);
                }
                
                // Format CPF on input
                if (input.name === 'cpf') {
                    formatCPF(input);
                }
                
                // Format currency values
                if (input.name === 'valor' && input.type === 'number') {
                    formatCurrency(input);
                }
            });
        });
    }

    function validateForm(form) {
        let isValid = true;
        const requiredFields = form.querySelectorAll('[required]');
        
        requiredFields.forEach(function(field) {
            if (!validateField(field)) {
                isValid = false;
            }
        });

        return isValid;
    }

    function validateField(field) {
        const value = field.value.trim();
        const fieldType = field.type;
        let isValid = true;
        let errorMessage = '';

        // Check if required field is empty
        if (field.hasAttribute('required') && !value) {
            isValid = false;
            errorMessage = 'Este campo é obrigatório.';
        }
        
        // Email validation
        else if (fieldType === 'email' && value) {
            const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
            if (!emailRegex.test(value)) {
                isValid = false;
                errorMessage = 'Digite um email válido.';
            }
        }
        
        // Phone validation
        else if (field.name === 'phone' || field.name === 'cliente_phone') {
            const phoneRegex = /^\(\d{2}\)\s\d{4,5}-\d{4}$/;
            if (value && !phoneRegex.test(value)) {
                isValid = false;
                errorMessage = 'Digite um telefone válido: (11) 99999-9999';
            }
        }
        
        // CPF validation
        else if (field.name === 'cpf') {
            // Remove non-digit characters for validation
            const cpfClean = value.replace(/\D/g, '');
            if (value && cpfClean.length !== 11) {
                isValid = false;
                errorMessage = 'CPF deve ter exatamente 11 dígitos';
            }
        }
        
        // Password validation
        else if (fieldType === 'password' && value) {
            if (value.length < 6) {
                isValid = false;
                errorMessage = 'A senha deve ter pelo menos 6 caracteres.';
            }
        }
        
        // Number validation
        else if (fieldType === 'number' && value) {
            const numValue = parseFloat(value);
            if (isNaN(numValue) || numValue <= 0) {
                isValid = false;
                errorMessage = 'Digite um valor válido maior que zero.';
            }
        }

        // Show/hide error message
        if (isValid) {
            clearFieldError(field);
        } else {
            showFieldError(field, errorMessage);
        }

        return isValid;
    }

    function showFieldError(field, message) {
        clearFieldError(field);
        
        field.classList.add('is-invalid');
        
        const errorDiv = document.createElement('div');
        errorDiv.className = 'invalid-feedback';
        errorDiv.textContent = message;
        
        field.parentNode.appendChild(errorDiv);
    }

    function clearFieldError(field) {
        field.classList.remove('is-invalid');
        
        const errorFeedback = field.parentNode.querySelector('.invalid-feedback');
        if (errorFeedback) {
            errorFeedback.remove();
        }
    }

    // === UI COMPONENTS ===
    function initializeUIComponents() {
        // Initialize tooltips
        const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
        tooltipTriggerList.map(function(tooltipTriggerEl) {
            return new bootstrap.Tooltip(tooltipTriggerEl);
        });

        // Initialize popovers
        const popoverTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="popover"]'));
        popoverTriggerList.map(function(popoverTriggerEl) {
            return new bootstrap.Popover(popoverTriggerEl);
        });

        // Phone number formatting
        initializePhoneFormatting();
        
        // Currency formatting
        initializeCurrencyFormatting();
        
        // Date/time inputs
        initializeDateTimeInputs();
        
        // Copy to clipboard functionality
        initializeClipboard();
    }

    function initializePhoneFormatting() {
        const phoneInputs = document.querySelectorAll('input[type="tel"], input[name*="phone"]');
        
        phoneInputs.forEach(function(input) {
            input.addEventListener('input', function(e) {
                let value = e.target.value.replace(/\D/g, '');
                
                if (value.length <= 11) {
                    if (value.length <= 2) {
                        value = value.replace(/^(\d{0,2})/, '($1');
                    } else if (value.length <= 7) {
                        value = value.replace(/^(\d{2})(\d{0,5})/, '($1) $2');
                    } else {
                        value = value.replace(/^(\d{2})(\d{5})(\d{0,4})/, '($1) $2-$3');
                    }
                }
                
                e.target.value = value;
            });
        });
    }

    function initializeCurrencyFormatting() {
        const currencyInputs = document.querySelectorAll('input[name="valor"], input[data-currency="true"]');
        
        currencyInputs.forEach(function(input) {
            // Formatação em tempo real durante a digitação
            input.addEventListener('input', function(e) {
                formatCurrencyRealTime(e.target);
            });
            
            // Formatação final quando sai do campo
            input.addEventListener('blur', function(e) {
                formatCurrencyFinal(e.target);
            });
        });
    }

    function formatCurrencyRealTime(input) {
        let value = input.value.replace(/[^\d]/g, ''); // Só números
        
        if (value.length === 0) {
            input.value = '';
            return;
        }
        
        // Converte para centavos e formata
        const numericValue = parseInt(value);
        const formatted = formatCurrencyValue(numericValue / 100);
        input.value = formatted;
        
        // Posiciona cursor no final
        setTimeout(() => {
            input.setSelectionRange(input.value.length, input.value.length);
        }, 0);
    }

    function formatCurrencyFinal(input) {
        let value = input.value.replace(/[^\d,]/g, '');
        
        if (value === '') {
            return;
        }
        
        // Converter vírgula para ponto para parseFloat
        let numericValue = parseFloat(value.replace(',', '.'));
        
        if (isNaN(numericValue) || numericValue < 0.01) {
            numericValue = 0.01; // Valor mínimo
        }
        
        input.value = formatCurrencyValue(numericValue);
    }

    function formatCurrencyValue(value) {
        return value.toLocaleString('pt-BR', {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2
        });
    }

    function initializeDateTimeInputs() {
        const dateTimeInputs = document.querySelectorAll('input[type="datetime-local"]');
        
        dateTimeInputs.forEach(function(input) {
            // Set minimum date to current date/time
            const now = new Date();
            const year = now.getFullYear();
            const month = String(now.getMonth() + 1).padStart(2, '0');
            const day = String(now.getDate()).padStart(2, '0');
            const hours = String(now.getHours()).padStart(2, '0');
            const minutes = String(now.getMinutes()).padStart(2, '0');
            
            const minDateTime = `${year}-${month}-${day}T${hours}:${minutes}`;
            input.min = minDateTime;
        });
    }

    function initializeClipboard() {
        // Copy to clipboard functionality
        window.copyToClipboard = function(text) {
            if (navigator.clipboard) {
                navigator.clipboard.writeText(text).then(function() {
                    showNotification('Link copiado para a área de transferência!', 'success');
                }).catch(function() {
                    fallbackCopyToClipboard(text);
                });
            } else {
                fallbackCopyToClipboard(text);
            }
        };
        
        function fallbackCopyToClipboard(text) {
            const textArea = document.createElement('textarea');
            textArea.value = text;
            textArea.style.position = 'fixed';
            textArea.style.left = '-999999px';
            textArea.style.top = '-999999px';
            document.body.appendChild(textArea);
            textArea.focus();
            textArea.select();
            
            try {
                document.execCommand('copy');
                showNotification('Link copiado para a área de transferência!', 'success');
            } catch (err) {
                showNotification('Erro ao copiar link. Copie manualmente.', 'error');
            }
            
            document.body.removeChild(textArea);
        }
    }

    // === AJAX HANDLERS ===
    function initializeAjaxHandlers() {
        // Real-time order status updates
        initializeOrderStatusUpdates();
        
        // Form submissions with AJAX
        initializeAjaxForms();
        
        // Auto-refresh for dashboard data
        initializeAutoRefresh();
    }

    function initializeOrderStatusUpdates() {
        const orderElements = document.querySelectorAll('[data-order-id]');
        
        if (orderElements.length > 0) {
            // Check for updates every 15 seconds - otimizado
            const updateInterval = 15000;
            
            // Primeira atualização imediata
            setTimeout(() => {
                orderElements.forEach(function(element) {
                    const orderId = element.getAttribute('data-order-id');
                    updateOrderStatus(orderId, element);
                });
            }, 2000);
            
            // Atualizações periódicas
            setInterval(function() {
                orderElements.forEach(function(element) {
                    const orderId = element.getAttribute('data-order-id');
                    updateOrderStatus(orderId, element);
                });
            }, updateInterval);
        }
    }

    function updateOrderStatus(orderId, element) {
        fetch(`/api/order_status/${orderId}`)
            .then(function(response) {
                if (response.ok) {
                    return response.json();
                }
                throw new Error('Network response was not ok');
            })
            .then(function(data) {
                if (data.status) {
                    updateOrderStatusDisplay(element, data.status);
                }
            })
            .catch(function(error) {
                console.log('Error updating order status:', error);
            });
    }

    function updateOrderStatusDisplay(element, status) {
        const statusBadge = element.querySelector('.order-status-badge');
        if (statusBadge) {
            statusBadge.className = 'badge order-status-badge ' + getStatusClass(status);
            statusBadge.textContent = getStatusText(status);
        }
    }

    function getStatusClass(status) {
        const statusClasses = {
            'pendente': 'bg-warning',
            'aceito': 'bg-success',
            'garantido': 'bg-primary',
            'finalizado': 'bg-info',
            'aguardando_confirmacao_cliente': 'bg-warning text-dark',
            'contestado': 'bg-danger',
            'em_mediacao': 'bg-secondary',
            'cancelado': 'bg-danger',
            'em_disputa': 'bg-warning'
        };
        return statusClasses[status] || 'bg-secondary';
    }

    function getStatusText(status) {
        const statusTexts = {
            'pendente': 'Pendente',
            'aceito': 'Aceito',
            'garantido': 'Garantido',
            'finalizado': 'Finalizado',
            'aguardando_confirmacao_cliente': 'Aguardando Confirmação',
            'contestado': 'Contestado',
            'em_mediacao': 'Em Mediação',
            'cancelado': 'Cancelado',
            'em_disputa': 'Em Disputa'
        };
        return statusTexts[status] || status;
    }

    function initializeAjaxForms() {
        const ajaxForms = document.querySelectorAll('form[data-ajax="true"]');
        
        ajaxForms.forEach(function(form) {
            form.addEventListener('submit', function(e) {
                e.preventDefault();
                submitFormAjax(form);
            });
        });
    }

    function submitFormAjax(form) {
        const formData = new FormData(form);
        const url = form.action || window.location.href;
        const method = form.method || 'POST';
        
        // Show loading state
        const submitButton = form.querySelector('button[type="submit"]');
        const originalText = submitButton.innerHTML;
        submitButton.innerHTML = '<i class="fas fa-spinner fa-spin me-2"></i>Processando...';
        submitButton.disabled = true;
        
        fetch(url, {
            method: method,
            body: formData,
            headers: {
                'X-Requested-With': 'XMLHttpRequest'
            }
        })
        .then(function(response) {
            return response.json();
        })
        .then(function(data) {
            if (data.success) {
                showNotification(data.message, 'success');
                if (data.redirect) {
                    setTimeout(function() {
                        window.location.href = data.redirect;
                    }, 1500);
                }
            } else {
                showNotification(data.message || 'Erro ao processar solicitação', 'error');
            }
        })
        .catch(function(error) {
            console.error('Ajax form error:', error);
            showNotification('Erro de comunicação com o servidor', 'error');
        })
        .finally(function() {
            // Restore button state
            submitButton.innerHTML = originalText;
            submitButton.disabled = false;
        });
    }

    // === MOBILE OPTIMIZATIONS ===
    function initializeMobileOptimizations() {
        // Touch-friendly interactions
        if (isMobileDevice()) {
            document.body.classList.add('mobile-device');
            
            // Larger touch targets
            const buttons = document.querySelectorAll('.btn');
            buttons.forEach(function(button) {
                if (!button.classList.contains('btn-lg')) {
                    button.style.minHeight = '44px';
                    button.style.minWidth = '44px';
                }
            });
            
            // Prevent zoom on input focus
            const inputs = document.querySelectorAll('input, select, textarea');
            inputs.forEach(function(input) {
                input.addEventListener('focus', function() {
                    if (input.type !== 'range') {
                        const viewport = document.querySelector('meta[name="viewport"]');
                        if (viewport) {
                            viewport.setAttribute('content', 'width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no');
                        }
                    }
                });
                
                input.addEventListener('blur', function() {
                    const viewport = document.querySelector('meta[name="viewport"]');
                    if (viewport) {
                        viewport.setAttribute('content', 'width=device-width, initial-scale=1.0');
                    }
                });
            });
        }
    }

    function isMobileDevice() {
        return (typeof window.orientation !== "undefined") || (navigator.userAgent.indexOf('IEMobile') !== -1);
    }

    // === ACCESSIBILITY ===
    function initializeAccessibility() {
        // Skip to main content link
        addSkipToMainLink();
        
        // Enhanced keyboard navigation
        initializeKeyboardNavigation();
        
        // ARIA live regions for notifications
        createAriaLiveRegion();
        
        // Focus management for modals
        initializeModalFocusManagement();
    }

    function addSkipToMainLink() {
        const skipLink = document.createElement('a');
        skipLink.href = '#main-content';
        skipLink.textContent = 'Pular para o conteúdo principal';
        skipLink.className = 'skip-to-main visually-hidden-focusable';
        skipLink.style.cssText = `
            position: absolute;
            top: -40px;
            left: 6px;
            z-index: 1000;
            color: white;
            background: #000;
            padding: 8px;
            text-decoration: none;
            border-radius: 4px;
        `;
        
        skipLink.addEventListener('focus', function() {
            this.style.top = '6px';
        });
        
        skipLink.addEventListener('blur', function() {
            this.style.top = '-40px';
        });
        
        document.body.insertBefore(skipLink, document.body.firstChild);
        
        // Add main content ID if not exists
        const main = document.querySelector('main');
        if (main && !main.id) {
            main.id = 'main-content';
        }
    }

    function initializeKeyboardNavigation() {
        // Enhanced tab navigation
        document.addEventListener('keydown', function(e) {
            // Close modals with Escape key
            if (e.key === 'Escape') {
                const openModal = document.querySelector('.modal.show');
                if (openModal) {
                    const modal = bootstrap.Modal.getInstance(openModal);
                    if (modal) {
                        modal.hide();
                    }
                }
            }
        });
        
        // Add visible focus indicators
        document.addEventListener('keydown', function(e) {
            if (e.key === 'Tab') {
                document.body.classList.add('keyboard-navigation');
            }
        });
        
        document.addEventListener('mousedown', function() {
            document.body.classList.remove('keyboard-navigation');
        });
    }

    function createAriaLiveRegion() {
        const liveRegion = document.createElement('div');
        liveRegion.id = 'aria-live-region';
        liveRegion.setAttribute('aria-live', 'polite');
        liveRegion.setAttribute('aria-atomic', 'true');
        liveRegion.style.cssText = `
            position: absolute;
            left: -10000px;
            width: 1px;
            height: 1px;
            overflow: hidden;
        `;
        document.body.appendChild(liveRegion);
    }

    function initializeModalFocusManagement() {
        const modals = document.querySelectorAll('.modal');
        
        modals.forEach(function(modal) {
            modal.addEventListener('shown.bs.modal', function() {
                const firstFocusable = modal.querySelector('input, button, select, textarea, [tabindex]:not([tabindex="-1"])');
                if (firstFocusable) {
                    firstFocusable.focus();
                }
            });
        });
    }

    // === UTILITY FUNCTIONS ===
    function showNotification(message, type) {
        type = type || 'info';
        
        const alertClass = type === 'error' ? 'danger' : type;
        const iconClass = {
            'success': 'fa-check-circle',
            'error': 'fa-exclamation-circle',
            'warning': 'fa-exclamation-triangle',
            'info': 'fa-info-circle'
        };
        
        const alertHTML = `
            <div class="alert alert-${alertClass} alert-dismissible fade show notification-alert" role="alert">
                <i class="fas ${iconClass[type] || iconClass.info} me-2"></i>
                ${message}
                <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
            </div>
        `;
        
        // Find or create notification container
        let container = document.getElementById('notification-container');
        if (!container) {
            container = document.createElement('div');
            container.id = 'notification-container';
            container.style.cssText = `
                position: fixed;
                top: 20px;
                right: 20px;
                z-index: 1050;
                max-width: 400px;
            `;
            document.body.appendChild(container);
        }
        
        container.insertAdjacentHTML('beforeend', alertHTML);
        
        // Auto-remove after 5 seconds
        const alert = container.lastElementChild;
        setTimeout(function() {
            if (alert && alert.parentNode) {
                alert.remove();
            }
        }, 60000);
        
        // Announce to screen readers
        const liveRegion = document.getElementById('aria-live-region');
        if (liveRegion) {
            liveRegion.textContent = message;
        }
    }

    function showLoading() {
        const loadingHTML = `
            <div class="spinner-overlay" id="loading-overlay">
                <div class="spinner-border text-primary" role="status">
                    <span class="visually-hidden">Carregando...</span>
                </div>
            </div>
        `;
        document.body.insertAdjacentHTML('beforeend', loadingHTML);
    }

    function hideLoading() {
        const loadingOverlay = document.getElementById('loading-overlay');
        if (loadingOverlay) {
            loadingOverlay.remove();
        }
    }

    // === FORMATTING FUNCTIONS ===
    function formatPhone(input) {
        let value = input.value.replace(/\D/g, '');
        
        if (value.length >= 11) {
            value = value.replace(/(\d{2})(\d{5})(\d{4})/, '($1) $2-$3');
        } else if (value.length >= 7) {
            value = value.replace(/(\d{2})(\d{4})(\d+)/, '($1) $2-$3');
        } else if (value.length >= 3) {
            value = value.replace(/(\d{2})(\d+)/, '($1) $2');
        }
        
        input.value = value;
    }
    
    function formatCPF(input) {
        let value = input.value.replace(/\D/g, '');
        
        // Limita a 11 dígitos
        value = value.slice(0, 11);
        
        if (value.length >= 9) {
            value = value.replace(/(\d{3})(\d{3})(\d{3})(\d+)/, '$1.$2.$3-$4');
        } else if (value.length >= 6) {
            value = value.replace(/(\d{3})(\d{3})(\d+)/, '$1.$2.$3');
        } else if (value.length >= 3) {
            value = value.replace(/(\d{3})(\d+)/, '$1.$2');
        }
        
        input.value = value;
    }
    
    function formatCurrency(input) {
        let value = input.value.replace(/[^\d.,]/g, '');
        
        if (value) {
            // Normalize comma to dot for decimal separator
            value = value.replace(',', '.');
            
            // Ensure we have at most 2 decimal places
            const parts = value.split('.');
            if (parts[1] && parts[1].length > 2) {
                parts[1] = parts[1].substring(0, 2);
                value = parts.join('.');
            }
            input.value = value;
        }
    }
    
    function formatCurrencyDisplay(value) {
        return new Intl.NumberFormat('pt-BR', {
            style: 'currency',
            currency: 'BRL',
            minimumFractionDigits: 2,
            maximumFractionDigits: 2
        }).format(value);
    }
    
    function formatTokenDisplay(value) {
        return new Intl.NumberFormat('pt-BR', {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2
        }).format(value);
    }

    function formatDate(date) {
        return new Intl.DateTimeFormat('pt-BR', {
            day: '2-digit',
            month: '2-digit',
            year: 'numeric',
            hour: '2-digit',
            minute: '2-digit'
        }).format(new Date(date));
    }

    // === WELCOME POPUP ===
    function initializeWelcomePopup() {
        // Check if user has chosen to hide the popup
        const hideWelcomePopup = localStorage.getItem('hideWelcomePopup');
        
        // Check if user should see welcome popup (set by backend)
        if (window.showWelcomePopup && hideWelcomePopup !== 'true') {
            setTimeout(showWelcomeModal, 500); // Small delay for smooth appearance
        }
    }
    
    function showWelcomeModal() {
        const overlay = createWelcomeOverlay();
        document.body.appendChild(overlay);
        
        // Focus trap for accessibility
        const modal = overlay.querySelector('.welcome-modal');
        modal.focus();
        
        // Close on overlay click
        overlay.addEventListener('click', function(e) {
            if (e.target === overlay) {
                closeWelcomeModal();
            }
        });
        
        // Close on escape key
        document.addEventListener('keydown', function(e) {
            if (e.key === 'Escape') {
                closeWelcomeModal();
            }
        });
    }
    
    function createWelcomeOverlay() {
        const overlay = document.createElement('div');
        overlay.className = 'welcome-overlay';
        
        const modal = document.createElement('div');
        modal.className = 'welcome-modal';
        modal.setAttribute('tabindex', '-1');
        
        modal.innerHTML = `
            <div class="welcome-header">
                <div class="welcome-logo">
                    <i class="fas fa-handshake"></i>
                </div>
                <h2 class="mb-0">Bem-vindo ao <span class="brand-text">Combinado</span>!</h2>
                <p class="mb-0 mt-2">Sua plataforma de garantia de pagamentos</p>
            </div>
            
            <div class="welcome-body">
                <div class="welcome-step">
                    <div class="welcome-step-icon">
                        <i class="fas fa-user-plus"></i>
                    </div>
                    <div class="welcome-step-content">
                        <h5>1. Complete seu Perfil</h5>
                        <p class="mb-0">Adicione suas informações pessoais e configure sua conta para começar a usar a plataforma.</p>
                    </div>
                </div>
                
                <div class="welcome-step">
                    <div class="welcome-step-icon">
                        <i class="fas fa-coins"></i>
                    </div>
                    <div class="welcome-step-content">
                        <h5>2. Adquira Tokens</h5>
                        <p class="mb-0">Compre Tokens Combinado (1:1 com Real) para participar de transações seguras na plataforma.</p>
                    </div>
                </div>
                
                <div class="welcome-step">
                    <div class="welcome-step-icon">
                        <i class="fas fa-handshake"></i>
                    </div>
                    <div class="welcome-step-content">
                        <h5>3. Crie ou Aceite Ordens</h5>
                        <p class="mb-0">Como prestador, crie ordens de serviço. Como cliente, aceite convites e garanta seus pagamentos.</p>
                    </div>
                </div>
                
                <div class="welcome-step">
                    <div class="welcome-step-icon">
                        <i class="fas fa-shield-alt"></i>
                    </div>
                    <div class="welcome-step-content">
                        <h5>4. Proteção Total</h5>
                        <p class="mb-0">Seus tokens ficam em garantia até a conclusão do serviço. Segurança máxima para ambas as partes!</p>
                    </div>
                </div>
            </div>
            
            <div class="welcome-footer">
                <div class="form-check mb-3 text-start">
                    <input class="form-check-input" type="checkbox" id="dontShowAgain">
                    <label class="form-check-label" for="dontShowAgain">
                        Não mostrar novamente
                    </label>
                </div>
                <button class="welcome-close-btn" onclick="closeWelcomeModal()">
                    <i class="fas fa-rocket me-2"></i>Começar Agora!
                </button>
                <p class="text-muted mt-3 mb-0 small">
                    <i class="fas fa-info-circle me-1"></i>
                    Este guia aparece apenas no seu primeiro acesso
                </p>
            </div>
        `;
        
        overlay.appendChild(modal);
        return overlay;
    }
    
    function closeWelcomeModal() {
        const overlay = document.querySelector('.welcome-overlay');
        if (overlay) {
            // Check if "don't show again" is checked
            const dontShowAgain = document.getElementById('dontShowAgain');
            if (dontShowAgain && dontShowAgain.checked) {
                // Store preference in localStorage
                localStorage.setItem('hideWelcomePopup', 'true');
            }
            
            overlay.style.animation = 'fadeInOverlay 0.2s reverse';
            setTimeout(() => {
                overlay.remove();
            }, 200);
        }
    }
    
    // Make closeWelcomeModal globally available
    window.closeWelcomeModal = closeWelcomeModal;
    
    // === AUTO-REFRESH FUNCTIONALITY ===
    function initializeAutoRefresh() {
        const refreshInterval = 30000; // 30 segundos
        
        // Verificar se estamos em uma página que precisa de auto-refresh
        const currentPath = window.location.pathname;
        
        if (currentPath.includes('/prestador') || currentPath.includes('/cliente') || currentPath.includes('/admin')) {
            // Primeira atualização após 5 segundos
            setTimeout(updateDashboardData, 5000);
            
            // Atualizações periódicas
            setInterval(updateDashboardData, refreshInterval);
            
            console.log('Auto-refresh habilitado para:', currentPath);
        }
    }
    
    function updateDashboardData() {
        const currentPath = window.location.pathname;
        
        if (currentPath.includes('/admin')) {
            updateAdminStats();
        } else {
            updateUserData();
        }
    }
    
    function updateUserData() {
        fetch('/api/user_data')
            .then(response => response.json())
            .then(data => {
                if (data.error) {
                    console.error('Erro ao buscar dados:', data.error);
                    return;
                }
                
                // Atualizar saldos com formatação correta
                updateElement('.saldo-tokens', formatTokenDisplay(data.saldo_tokens));
                updateElement('.saldo-garantia', formatTokenDisplay(data.saldo_garantia));
                updateElement('.total-tokens', formatTokenDisplay(data.total_tokens));
                
                // Atualizar estatísticas específicas por papel
                if (data.role === 'prestador') {
                    updateElement('.convites-aceitos', data.convites_aceitos);
                } else {
                    updateElement('.ordens-pendentes', data.pending_orders);
                }
                
                console.log('Dados do usuário atualizados:', data.role);
            })
            .catch(error => {
                console.error('Erro na atualização automática:', error);
            });
    }
    
    function updateAdminStats() {
        fetch('/api/admin_stats')
            .then(response => response.json())
            .then(data => {
                if (data.error) {
                    console.error('Erro ao buscar stats admin:', data.error);
                    return;
                }
                
                // Atualizar estatísticas administrativas
                updateElement('.total-users', data.total_users);
                updateElement('.total-orders', data.total_orders);
                updateElement('.total-transactions', data.total_transactions);
                updateElement('.admin-tokens', data.admin_tokens.toFixed(2));
                
                console.log('Stats administrativas atualizadas');
            })
            .catch(error => {
                console.error('Erro na atualização admin:', error);
            });
    }
    
    function updateElement(selector, value) {
        const elements = document.querySelectorAll(selector);
        elements.forEach(element => {
            if (element.textContent !== value.toString()) {
                element.textContent = value;
                // Efeito visual de atualização
                element.style.transition = 'color 0.3s ease';
                element.style.color = '#28a745';
                setTimeout(() => {
                    element.style.color = '';
                }, 1000);
            }
        });
    }

    // === GLOBAL FUNCTIONS ===
    // Make some functions globally available
    window.CombinadoApp = {
        showNotification: showNotification,
        showLoading: showLoading,
        hideLoading: hideLoading,
        formatCurrency: formatCurrency,
        formatCurrencyDisplay: formatCurrencyDisplay,
        formatTokenDisplay: formatTokenDisplay,
        formatDate: formatDate,
        copyToClipboard: window.copyToClipboard,
        updateDashboardData: updateDashboardData
    };

    // === ERROR HANDLING ===
    window.addEventListener('error', function(e) {
        console.error('JavaScript error:', e.error);
        // In production, you might want to send this to a logging service
    });

    window.addEventListener('unhandledrejection', function(e) {
        console.error('Unhandled promise rejection:', e.reason);
        // In production, you might want to send this to a logging service
    });

})();
