/* ======================================
   SISTEMA INTERATIVO COMBINADO 2.0
   JavaScript Moderno e Responsivo
   ====================================== */

// ====================================== 
// 1. CONFIGURAÇÃO GLOBAL
// ====================================== 
const CombinateSystem = {
  theme: localStorage.getItem('theme') || 'light',
  isMobile: window.innerWidth < 768,
  isTablet: window.innerWidth >= 768 && window.innerWidth < 1024,
  isDesktop: window.innerWidth >= 1024,
  animations: true,
  touchDevice: 'ontouchstart' in window
};

// ====================================== 
// 2. INICIALIZAÇÃO
// ====================================== 
document.addEventListener('DOMContentLoaded', function() {
  initializeTheme();
  initializeNavigation();
  initializeForms();
  initializeModals();
  initializeTooltips();
  initializeAnimations();
  initializeDashboard();
  initializeCharts();
  initializeTables();
  initializeNotifications();
  initializeMobileOptimizations();
  initializeAccessibility();
});

// ====================================== 
// 3. TEMA E DARK MODE
// ====================================== 
function initializeTheme() {
  const themeToggle = document.querySelector('.theme-toggle');
  const body = document.body;
  
  // Apply saved theme
  if (CombinateSystem.theme === 'dark') {
    body.setAttribute('data-theme', 'dark');
  }
  
  if (themeToggle) {
    themeToggle.addEventListener('click', function() {
      const currentTheme = body.getAttribute('data-theme');
      const newTheme = currentTheme === 'dark' ? 'light' : 'dark';
      
      body.setAttribute('data-theme', newTheme);
      localStorage.setItem('theme', newTheme);
      CombinateSystem.theme = newTheme;
      
      // Animate theme change
      body.style.transition = 'all 0.3s ease';
      setTimeout(() => {
        body.style.transition = '';
      }, 300);
    });
  }
}

// ====================================== 
// 4. NAVEGAÇÃO RESPONSIVA
// ====================================== 
function initializeNavigation() {
  const mobileMenuBtn = document.querySelector('.mobile-menu-btn');
  const navbarMenu = document.querySelector('.navbar-menu');
  const navbar = document.querySelector('.navbar-modern');
  const sidebarToggle = document.querySelector('.sidebar-toggle');
  const sidebar = document.querySelector('.sidebar-modern');
  
  // Mobile menu toggle
  if (mobileMenuBtn && navbarMenu) {
    mobileMenuBtn.addEventListener('click', function() {
      this.classList.toggle('active');
      navbarMenu.classList.toggle('active');
      
      // Animate menu items
      const menuItems = navbarMenu.querySelectorAll('.navbar-item');
      menuItems.forEach((item, index) => {
        item.style.animation = navbarMenu.classList.contains('active')
          ? `slideInFromLeft 0.3s ${index * 0.1}s ease forwards`
          : '';
      });
    });
  }
  
  // Navbar scroll effect
  if (navbar) {
    let lastScroll = 0;
    window.addEventListener('scroll', function() {
      const currentScroll = window.pageYOffset;
      
      if (currentScroll > 50) {
        navbar.classList.add('scrolled');
      } else {
        navbar.classList.remove('scrolled');
      }
      
      // Hide/show on scroll
      if (currentScroll > lastScroll && currentScroll > 100) {
        navbar.style.transform = 'translateY(-100%)';
      } else {
        navbar.style.transform = 'translateY(0)';
      }
      
      lastScroll = currentScroll;
    });
  }
  
  // Sidebar toggle
  if (sidebarToggle && sidebar) {
    sidebarToggle.addEventListener('click', function() {
      sidebar.classList.toggle('active');
      
      // Create overlay
      let overlay = document.querySelector('.sidebar-overlay');
      if (!overlay) {
        overlay = document.createElement('div');
        overlay.className = 'sidebar-overlay';
        document.body.appendChild(overlay);
      }
      
      if (sidebar.classList.contains('active')) {
        overlay.classList.add('active');
        document.body.style.overflow = 'hidden';
      } else {
        overlay.classList.remove('active');
        document.body.style.overflow = '';
      }
      
      overlay.addEventListener('click', function() {
        sidebar.classList.remove('active');
        this.classList.remove('active');
        document.body.style.overflow = '';
      });
    });
  }
  
  // Active link highlighting
  const currentPath = window.location.pathname;
  document.querySelectorAll('.navbar-link, .sidebar-link').forEach(link => {
    if (link.getAttribute('href') === currentPath) {
      link.classList.add('active');
    }
  });
}

// ====================================== 
// 5. FORMULÁRIOS MODERNOS
// ====================================== 
function initializeForms() {
  // Floating labels
  document.querySelectorAll('.form-input-modern').forEach(input => {
    if (input.value) {
      input.classList.add('has-value');
    }
    
    input.addEventListener('focus', function() {
      this.parentElement.classList.add('focused');
    });
    
    input.addEventListener('blur', function() {
      this.parentElement.classList.remove('focused');
      if (this.value) {
        this.classList.add('has-value');
      } else {
        this.classList.remove('has-value');
      }
    });
  });
  
  // Form validation
  document.querySelectorAll('form').forEach(form => {
    form.addEventListener('submit', function(e) {
      if (!validateForm(this)) {
        e.preventDefault();
        showNotification('Por favor, corrija os erros no formulário', 'error');
      }
    });
  });
  
  // Input masks
  initializeInputMasks();
  
  // Password strength indicator
  initializePasswordStrength();
}

// Validação de formulário
function validateForm(form) {
  let isValid = true;
  
  // Email validation
  form.querySelectorAll('input[type="email"]').forEach(input => {
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!emailRegex.test(input.value)) {
      showFieldError(input, 'Email inválido');
      isValid = false;
    } else {
      clearFieldError(input);
    }
  });
  
  // Required fields
  form.querySelectorAll('[required]').forEach(input => {
    if (!input.value.trim()) {
      showFieldError(input, 'Campo obrigatório');
      isValid = false;
    } else {
      clearFieldError(input);
    }
  });
  
  // Phone validation
  form.querySelectorAll('input[type="tel"]').forEach(input => {
    const phoneRegex = /^\(\d{2}\) \d{4,5}-\d{4}$/;
    if (input.value && !phoneRegex.test(input.value)) {
      showFieldError(input, 'Telefone inválido');
      isValid = false;
    } else {
      clearFieldError(input);
    }
  });
  
  // CPF/CNPJ validation
  form.querySelectorAll('.cpf-cnpj').forEach(input => {
    if (input.value && !validateCPFCNPJ(input.value)) {
      showFieldError(input, 'CPF/CNPJ inválido');
      isValid = false;
    } else {
      clearFieldError(input);
    }
  });
  
  return isValid;
}

// Máscaras de input
function initializeInputMasks() {
  // Phone mask
  document.querySelectorAll('input[type="tel"]').forEach(input => {
    input.addEventListener('input', function(e) {
      let value = e.target.value.replace(/\D/g, '');
      if (value.length <= 11) {
        value = value.replace(/^(\d{2})(\d{5})(\d{4})/, '($1) $2-$3');
        value = value.replace(/^(\d{2})(\d{4})(\d{4})/, '($1) $2-$3');
      }
      e.target.value = value;
    });
  });
  
  // Money mask
  document.querySelectorAll('.money').forEach(input => {
    input.addEventListener('input', function(e) {
      let value = e.target.value.replace(/\D/g, '');
      value = (value / 100).toFixed(2);
      value = value.replace('.', ',');
      value = value.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
      e.target.value = 'R$ ' + value;
    });
  });
  
  // CPF/CNPJ mask
  document.querySelectorAll('.cpf-cnpj').forEach(input => {
    input.addEventListener('input', function(e) {
      let value = e.target.value.replace(/\D/g, '');
      if (value.length <= 11) {
        value = value.replace(/^(\d{3})(\d{3})(\d{3})(\d{2})/, '$1.$2.$3-$4');
      } else {
        value = value.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})/, '$1.$2.$3/$4-$5');
      }
      e.target.value = value;
    });
  });
  
  // Date mask
  document.querySelectorAll('.date-mask').forEach(input => {
    input.addEventListener('input', function(e) {
      let value = e.target.value.replace(/\D/g, '');
      value = value.replace(/^(\d{2})(\d{2})(\d{4})/, '$1/$2/$3');
      e.target.value = value;
    });
  });
}

// Indicador de força de senha
function initializePasswordStrength() {
  document.querySelectorAll('input[type="password"]').forEach(input => {
    if (!input.classList.contains('no-strength')) {
      const container = input.parentElement;
      const indicator = document.createElement('div');
      indicator.className = 'password-strength-indicator';
      indicator.innerHTML = `
        <div class="strength-bars">
          <span class="strength-bar"></span>
          <span class="strength-bar"></span>
          <span class="strength-bar"></span>
          <span class="strength-bar"></span>
        </div>
        <span class="strength-text"></span>
      `;
      container.appendChild(indicator);
      
      input.addEventListener('input', function() {
        const strength = calculatePasswordStrength(this.value);
        updatePasswordStrengthIndicator(indicator, strength);
      });
    }
  });
}

function calculatePasswordStrength(password) {
  let strength = 0;
  
  if (password.length >= 8) strength++;
  if (password.length >= 12) strength++;
  if (/[a-z]/.test(password) && /[A-Z]/.test(password)) strength++;
  if (/\d/.test(password)) strength++;
  if (/[!@#$%^&*(),.?":{}|<>]/.test(password)) strength++;
  
  return Math.min(strength, 4);
}

function updatePasswordStrengthIndicator(indicator, strength) {
  const bars = indicator.querySelectorAll('.strength-bar');
  const text = indicator.querySelector('.strength-text');
  const strengths = ['Muito fraca', 'Fraca', 'Média', 'Forte', 'Muito forte'];
  const colors = ['#ef4444', '#f59e0b', '#eab308', '#84cc16', '#22c55e'];
  
  bars.forEach((bar, index) => {
    if (index < strength) {
      bar.style.backgroundColor = colors[strength - 1];
      bar.style.opacity = '1';
    } else {
      bar.style.backgroundColor = '#e5e7eb';
      bar.style.opacity = '0.3';
    }
  });
  
  text.textContent = strengths[strength - 1] || '';
  text.style.color = colors[strength - 1] || '#6b7280';
}

// ====================================== 
// 6. MODAIS
// ====================================== 
function initializeModals() {
  // Open modal
  document.querySelectorAll('[data-modal-trigger]').forEach(trigger => {
    trigger.addEventListener('click', function(e) {
      e.preventDefault();
      const modalId = this.getAttribute('data-modal-trigger');
      const modal = document.getElementById(modalId);
      if (modal) {
        openModal(modal);
      }
    });
  });
  
  // Close modal
  document.querySelectorAll('.modal-close-modern, [data-modal-close]').forEach(closer => {
    closer.addEventListener('click', function() {
      const modal = this.closest('.modal-modern');
      if (modal) {
        closeModal(modal);
      }
    });
  });
  
  // Close on overlay click
  document.querySelectorAll('.modal-modern').forEach(modal => {
    modal.addEventListener('click', function(e) {
      if (e.target === this) {
        closeModal(this);
      }
    });
  });
  
  // Close on ESC key
  document.addEventListener('keydown', function(e) {
    if (e.key === 'Escape') {
      const activeModal = document.querySelector('.modal-modern.active');
      if (activeModal) {
        closeModal(activeModal);
      }
    }
  });
}

function openModal(modal) {
  modal.classList.add('active');
  document.body.style.overflow = 'hidden';
  
  // Animate modal content
  const content = modal.querySelector('.modal-content-modern');
  if (content) {
    content.style.animation = 'scaleIn 0.3s ease';
  }
  
  // Focus first input
  setTimeout(() => {
    const firstInput = modal.querySelector('input, textarea, select');
    if (firstInput) {
      firstInput.focus();
    }
  }, 300);
}

function closeModal(modal) {
  modal.classList.remove('active');
  document.body.style.overflow = '';
  
  // Reset form if exists
  const form = modal.querySelector('form');
  if (form) {
    form.reset();
    clearFormErrors(form);
  }
}

// ====================================== 
// 7. TOOLTIPS
// ====================================== 
function initializeTooltips() {
  document.querySelectorAll('[data-tooltip]').forEach(element => {
    const tooltipText = element.getAttribute('data-tooltip');
    const tooltip = document.createElement('div');
    tooltip.className = 'tooltip';
    tooltip.textContent = tooltipText;
    
    element.addEventListener('mouseenter', function(e) {
      document.body.appendChild(tooltip);
      positionTooltip(tooltip, element);
      setTimeout(() => tooltip.classList.add('visible'), 10);
    });
    
    element.addEventListener('mouseleave', function() {
      tooltip.classList.remove('visible');
      setTimeout(() => {
        if (tooltip.parentElement) {
          tooltip.parentElement.removeChild(tooltip);
        }
      }, 300);
    });
  });
}

function positionTooltip(tooltip, element) {
  const rect = element.getBoundingClientRect();
  const tooltipRect = tooltip.getBoundingClientRect();
  
  let top = rect.top - tooltipRect.height - 10;
  let left = rect.left + (rect.width - tooltipRect.width) / 2;
  
  // Adjust if tooltip goes outside viewport
  if (top < 0) {
    top = rect.bottom + 10;
    tooltip.classList.add('bottom');
  }
  
  if (left < 0) {
    left = 10;
  } else if (left + tooltipRect.width > window.innerWidth) {
    left = window.innerWidth - tooltipRect.width - 10;
  }
  
  tooltip.style.top = top + 'px';
  tooltip.style.left = left + 'px';
}

// ====================================== 
// 8. ANIMAÇÕES
// ====================================== 
function initializeAnimations() {
  // Intersection Observer for scroll animations
  const observerOptions = {
    threshold: 0.1,
    rootMargin: '0px 0px -50px 0px'
  };
  
  const observer = new IntersectionObserver((entries) => {
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        entry.target.classList.add('animated');
        
        // Stagger animations for children
        const children = entry.target.querySelectorAll('.animate-child');
        children.forEach((child, index) => {
          setTimeout(() => {
            child.classList.add('animated');
          }, index * 100);
        });
      }
    });
  }, observerOptions);
  
  // Observe elements with animation classes
  document.querySelectorAll('.fade-in, .slide-up, .scale-in').forEach(element => {
    observer.observe(element);
  });
  
  // Parallax effect
  if (!CombinadeSystem.isMobile) {
    document.addEventListener('scroll', function() {
      const scrolled = window.pageYOffset;
      const parallaxElements = document.querySelectorAll('.parallax');
      
      parallaxElements.forEach(element => {
        const speed = element.getAttribute('data-speed') || 0.5;
        const yPos = -(scrolled * speed);
        element.style.transform = `translateY(${yPos}px)`;
      });
    });
  }
  
  // Smooth scroll for anchor links
  document.querySelectorAll('a[href^="#"]').forEach(anchor => {
    anchor.addEventListener('click', function(e) {
      e.preventDefault();
      const target = document.querySelector(this.getAttribute('href'));
      if (target) {
        target.scrollIntoView({
          behavior: 'smooth',
          block: 'start'
        });
      }
    });
  });
}

// ====================================== 
// 9. DASHBOARD
// ====================================== 
function initializeDashboard() {
  // Dashboard stats counter animation
  document.querySelectorAll('.stat-value').forEach(stat => {
    const value = parseInt(stat.textContent);
    if (!isNaN(value)) {
      animateCounter(stat, 0, value, 2000);
    }
  });
  
  // Dashboard cards hover effect
  document.querySelectorAll('.stat-card-modern').forEach(card => {
    card.addEventListener('mouseenter', function() {
      this.style.transform = 'translateY(-5px) scale(1.02)';
    });
    
    card.addEventListener('mouseleave', function() {
      this.style.transform = '';
    });
  });
  
  // Live time update
  updateDashboardTime();
  setInterval(updateDashboardTime, 60000);
  
  // Activity feed
  initializeActivityFeed();
}

function animateCounter(element, start, end, duration) {
  const range = end - start;
  const increment = range / (duration / 16);
  let current = start;
  
  const timer = setInterval(() => {
    current += increment;
    if (current >= end) {
      current = end;
      clearInterval(timer);
    }
    element.textContent = Math.floor(current).toLocaleString('pt-BR');
  }, 16);
}

function updateDashboardTime() {
  const timeElement = document.querySelector('.dashboard-time');
  if (timeElement) {
    const now = new Date();
    const options = { 
      weekday: 'long', 
      year: 'numeric', 
      month: 'long', 
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit'
    };
    timeElement.textContent = now.toLocaleDateString('pt-BR', options);
  }
}

function initializeActivityFeed() {
  const feed = document.querySelector('.activity-feed');
  if (feed) {
    // Simulated real-time updates
    setInterval(() => {
      checkForNewActivities();
    }, 30000);
  }
}

// ====================================== 
// 10. GRÁFICOS
// ====================================== 
function initializeCharts() {
  // Initialize chart containers
  const chartContainers = document.querySelectorAll('.chart-container');
  
  chartContainers.forEach(container => {
    const type = container.getAttribute('data-chart-type');
    const data = JSON.parse(container.getAttribute('data-chart-data') || '{}');
    
    if (type && data) {
      createChart(container, type, data);
    }
  });
}

function createChart(container, type, data) {
  // Simple chart rendering (would use Chart.js or similar in production)
  const canvas = document.createElement('canvas');
  container.appendChild(canvas);
  
  // Add placeholder animation
  canvas.style.opacity = '0';
  setTimeout(() => {
    canvas.style.transition = 'opacity 0.5s ease';
    canvas.style.opacity = '1';
  }, 100);
}

// ====================================== 
// 11. TABELAS INTERATIVAS
// ====================================== 
function initializeTables() {
  document.querySelectorAll('.table-modern').forEach(table => {
    // Sortable columns
    table.querySelectorAll('th[data-sortable]').forEach(header => {
      header.style.cursor = 'pointer';
      header.addEventListener('click', function() {
        sortTable(table, this.cellIndex);
      });
    });
    
    // Row selection
    if (table.classList.contains('selectable')) {
      table.querySelectorAll('tbody tr').forEach(row => {
        row.addEventListener('click', function() {
          this.classList.toggle('selected');
          updateSelectionCount(table);
        });
      });
    }
    
    // Search functionality
    const searchInput = document.querySelector(`[data-table-search="${table.id}"]`);
    if (searchInput) {
      searchInput.addEventListener('input', function() {
        filterTable(table, this.value);
      });
    }
  });
}

function sortTable(table, columnIndex) {
  const tbody = table.querySelector('tbody');
  const rows = Array.from(tbody.querySelectorAll('tr'));
  const header = table.querySelectorAll('th')[columnIndex];
  const isAscending = header.classList.contains('asc');
  
  rows.sort((a, b) => {
    const aValue = a.cells[columnIndex].textContent.trim();
    const bValue = b.cells[columnIndex].textContent.trim();
    
    if (!isNaN(aValue) && !isNaN(bValue)) {
      return isAscending ? bValue - aValue : aValue - bValue;
    }
    
    return isAscending 
      ? bValue.localeCompare(aValue)
      : aValue.localeCompare(bValue);
  });
  
  // Clear existing sort indicators
  table.querySelectorAll('th').forEach(th => {
    th.classList.remove('asc', 'desc');
  });
  
  // Set new sort indicator
  header.classList.add(isAscending ? 'desc' : 'asc');
  
  // Reorder rows
  rows.forEach(row => tbody.appendChild(row));
  
  // Animate reorder
  rows.forEach((row, index) => {
    row.style.animation = `slideInFromLeft 0.3s ${index * 0.05}s ease`;
  });
}

function filterTable(table, searchTerm) {
  const tbody = table.querySelector('tbody');
  const rows = tbody.querySelectorAll('tr');
  
  rows.forEach(row => {
    const text = row.textContent.toLowerCase();
    const match = text.includes(searchTerm.toLowerCase());
    row.style.display = match ? '' : 'none';
    
    if (match && searchTerm) {
      row.style.animation = 'highlight 0.5s ease';
    }
  });
  
  // Update results count
  const visibleRows = tbody.querySelectorAll('tr:not([style*="display: none"])');
  const countElement = document.querySelector(`[data-table-count="${table.id}"]`);
  if (countElement) {
    countElement.textContent = `${visibleRows.length} resultados`;
  }
}

// ====================================== 
// 12. NOTIFICAÇÕES
// ====================================== 
function initializeNotifications() {
  // Create notification container if it doesn't exist
  if (!document.querySelector('.toast-container')) {
    const container = document.createElement('div');
    container.className = 'toast-container';
    document.body.appendChild(container);
  }
}

function showNotification(message, type = 'info', duration = 5000) {
  const container = document.querySelector('.toast-container');
  const toast = document.createElement('div');
  toast.className = `toast-modern toast-${type}`;
  
  const icons = {
    success: '<i class="fas fa-check-circle"></i>',
    error: '<i class="fas fa-exclamation-circle"></i>',
    warning: '<i class="fas fa-exclamation-triangle"></i>',
    info: '<i class="fas fa-info-circle"></i>'
  };
  
  toast.innerHTML = `
    <span class="toast-icon">${icons[type] || icons.info}</span>
    <span class="toast-message">${message}</span>
    <button class="toast-close">&times;</button>
  `;
  
  container.appendChild(toast);
  
  // Auto dismiss
  setTimeout(() => {
    removeNotification(toast);
  }, duration);
  
  // Manual dismiss
  toast.querySelector('.toast-close').addEventListener('click', function() {
    removeNotification(toast);
  });
  
  // Animate in
  setTimeout(() => {
    toast.style.animation = 'slideInRight 0.3s ease';
  }, 10);
}

function removeNotification(toast) {
  toast.style.animation = 'slideOutRight 0.3s ease';
  setTimeout(() => {
    if (toast.parentElement) {
      toast.parentElement.removeChild(toast);
    }
  }, 300);
}

// ====================================== 
// 13. OTIMIZAÇÕES MOBILE
// ====================================== 
function initializeMobileOptimizations() {
  if (CombinadeSystem.isMobile) {
    // Touch gestures
    initializeTouchGestures();
    
    // Optimize images for mobile
    lazyLoadImages();
    
    // Disable hover effects on touch devices
    document.body.classList.add('touch-device');
    
    // Optimize animations for mobile
    reduceAnimations();
  }
  
  // Responsive tables
  makeTablesResponsive();
  
  // Mobile-specific navigation
  initializeMobileNavigation();
}

function initializeTouchGestures() {
  let touchStartX = 0;
  let touchEndX = 0;
  
  document.addEventListener('touchstart', function(e) {
    touchStartX = e.changedTouches[0].screenX;
  });
  
  document.addEventListener('touchend', function(e) {
    touchEndX = e.changedTouches[0].screenX;
    handleSwipeGesture();
  });
  
  function handleSwipeGesture() {
    const swipeDistance = touchEndX - touchStartX;
    const threshold = 50;
    
    if (Math.abs(swipeDistance) > threshold) {
      if (swipeDistance > 0) {
        // Swipe right - open sidebar
        const sidebar = document.querySelector('.sidebar-modern');
        if (sidebar && touchStartX < 50) {
          sidebar.classList.add('active');
        }
      } else {
        // Swipe left - close sidebar
        const sidebar = document.querySelector('.sidebar-modern');
        if (sidebar && sidebar.classList.contains('active')) {
          sidebar.classList.remove('active');
        }
      }
    }
  }
}

function lazyLoadImages() {
  const images = document.querySelectorAll('img[data-src]');
  const imageObserver = new IntersectionObserver((entries, observer) => {
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        const img = entry.target;
        img.src = img.dataset.src;
        img.removeAttribute('data-src');
        observer.unobserve(img);
      }
    });
  });
  
  images.forEach(img => imageObserver.observe(img));
}

function reduceAnimations() {
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    document.body.classList.add('reduce-motion');
    CombinadeSystem.animations = false;
  }
}

function makeTablesResponsive() {
  document.querySelectorAll('.table-modern').forEach(table => {
    if (CombinadeSystem.isMobile) {
      // Add data-label attributes for mobile view
      const headers = table.querySelectorAll('thead th');
      const rows = table.querySelectorAll('tbody tr');
      
      rows.forEach(row => {
        const cells = row.querySelectorAll('td');
        cells.forEach((cell, index) => {
          if (headers[index]) {
            cell.setAttribute('data-label', headers[index].textContent);
          }
        });
      });
    }
  });
}

function initializeMobileNavigation() {
  // Bottom navigation for mobile
  if (CombinadeSystem.isMobile) {
    const bottomNav = document.createElement('nav');
    bottomNav.className = 'bottom-navigation';
    bottomNav.innerHTML = `
      <a href="/dashboard" class="bottom-nav-item">
        <i class="fas fa-home"></i>
        <span>Início</span>
      </a>
      <a href="/orders" class="bottom-nav-item">
        <i class="fas fa-list"></i>
        <span>Ordens</span>
      </a>
      <a href="/wallet" class="bottom-nav-item">
        <i class="fas fa-wallet"></i>
        <span>Carteira</span>
      </a>
      <a href="/profile" class="bottom-nav-item">
        <i class="fas fa-user"></i>
        <span>Perfil</span>
      </a>
    `;
    
    if (!document.querySelector('.bottom-navigation')) {
      document.body.appendChild(bottomNav);
    }
  }
}

// ====================================== 
// 14. ACESSIBILIDADE
// ====================================== 
function initializeAccessibility() {
  // Keyboard navigation
  document.addEventListener('keydown', function(e) {
    // Tab trap for modals
    const activeModal = document.querySelector('.modal-modern.active');
    if (activeModal && e.key === 'Tab') {
      trapFocus(activeModal, e);
    }
    
    // Keyboard shortcuts
    if (e.ctrlKey || e.metaKey) {
      switch(e.key) {
        case 'k': // Open search
          e.preventDefault();
          openSearch();
          break;
        case '/': // Focus search
          e.preventDefault();
          focusSearch();
          break;
        case 's': // Save form
          e.preventDefault();
          saveCurrentForm();
          break;
      }
    }
  });
  
  // ARIA live regions for notifications
  const liveRegion = document.createElement('div');
  liveRegion.setAttribute('role', 'status');
  liveRegion.setAttribute('aria-live', 'polite');
  liveRegion.setAttribute('aria-atomic', 'true');
  liveRegion.className = 'sr-only';
  document.body.appendChild(liveRegion);
  
  // Skip to content link
  const skipLink = document.createElement('a');
  skipLink.href = '#main-content';
  skipLink.className = 'skip-link';
  skipLink.textContent = 'Pular para o conteúdo principal';
  document.body.insertBefore(skipLink, document.body.firstChild);
  
  // Focus management
  manageFocus();
}

function trapFocus(element, event) {
  const focusableElements = element.querySelectorAll(
    'a[href], button, textarea, input[type="text"], input[type="radio"], input[type="checkbox"], select'
  );
  const firstFocusable = focusableElements[0];
  const lastFocusable = focusableElements[focusableElements.length - 1];
  
  if (event.shiftKey) {
    if (document.activeElement === firstFocusable) {
      lastFocusable.focus();
      event.preventDefault();
    }
  } else {
    if (document.activeElement === lastFocusable) {
      firstFocusable.focus();
      event.preventDefault();
    }
  }
}

function manageFocus() {
  // Save and restore focus when opening/closing modals
  let previousFocus = null;
  
  document.addEventListener('modal-open', function(e) {
    previousFocus = document.activeElement;
    e.detail.modal.focus();
  });
  
  document.addEventListener('modal-close', function() {
    if (previousFocus) {
      previousFocus.focus();
      previousFocus = null;
    }
  });
}

// ====================================== 
// 15. FUNÇÕES AUXILIARES
// ====================================== 
function showFieldError(input, message) {
  const formGroup = input.closest('.form-group-modern') || input.parentElement;
  let errorElement = formGroup.querySelector('.field-error');
  
  if (!errorElement) {
    errorElement = document.createElement('span');
    errorElement.className = 'field-error';
    formGroup.appendChild(errorElement);
  }
  
  errorElement.textContent = message;
  input.classList.add('error');
}

function clearFieldError(input) {
  const formGroup = input.closest('.form-group-modern') || input.parentElement;
  const errorElement = formGroup.querySelector('.field-error');
  
  if (errorElement) {
    errorElement.remove();
  }
  
  input.classList.remove('error');
}

function clearFormErrors(form) {
  form.querySelectorAll('.field-error').forEach(error => error.remove());
  form.querySelectorAll('.error').forEach(input => input.classList.remove('error'));
}

function validateCPFCNPJ(value) {
  const cleanValue = value.replace(/\D/g, '');
  
  if (cleanValue.length === 11) {
    return validateCPF(cleanValue);
  } else if (cleanValue.length === 14) {
    return validateCNPJ(cleanValue);
  }
  
  return false;
}

function validateCPF(cpf) {
  if (cpf.length !== 11) return false;
  if (/^(\d)\1+$/.test(cpf)) return false;
  
  let sum = 0;
  for (let i = 0; i < 9; i++) {
    sum += parseInt(cpf.charAt(i)) * (10 - i);
  }
  
  let digit = 11 - (sum % 11);
  if (digit >= 10) digit = 0;
  if (digit !== parseInt(cpf.charAt(9))) return false;
  
  sum = 0;
  for (let i = 0; i < 10; i++) {
    sum += parseInt(cpf.charAt(i)) * (11 - i);
  }
  
  digit = 11 - (sum % 11);
  if (digit >= 10) digit = 0;
  if (digit !== parseInt(cpf.charAt(10))) return false;
  
  return true;
}

function validateCNPJ(cnpj) {
  if (cnpj.length !== 14) return false;
  if (/^(\d)\1+$/.test(cnpj)) return false;
  
  let length = cnpj.length - 2;
  let numbers = cnpj.substring(0, length);
  let digits = cnpj.substring(length);
  let sum = 0;
  let pos = length - 7;
  
  for (let i = length; i >= 1; i--) {
    sum += numbers.charAt(length - i) * pos--;
    if (pos < 2) pos = 9;
  }
  
  let result = sum % 11 < 2 ? 0 : 11 - sum % 11;
  if (result !== parseInt(digits.charAt(0))) return false;
  
  length++;
  numbers = cnpj.substring(0, length);
  sum = 0;
  pos = length - 7;
  
  for (let i = length; i >= 1; i--) {
    sum += numbers.charAt(length - i) * pos--;
    if (pos < 2) pos = 9;
  }
  
  result = sum % 11 < 2 ? 0 : 11 - sum % 11;
  if (result !== parseInt(digits.charAt(1))) return false;
  
  return true;
}

// Export functions for external use
window.CombinadeSystem = {
  ...CombinadeSystem,
  showNotification,
  openModal,
  closeModal,
  validateForm,
  showFieldError,
  clearFieldError,
  clearFormErrors
};

// ====================================== 
// FIM DO SISTEMA INTERATIVO
// ====================================== 