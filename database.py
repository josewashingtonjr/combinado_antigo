import mysql.connector
import logging
from mysql.connector import Error
from models import User, OrdemServico, Transacao, Configuracao, AdminUser

class Database:
    def __init__(self, config):
        self.config = config
        self.connection = None
    
    def connect(self):
        try:
            self.connection = mysql.connector.connect(
                host=self.config['MYSQL_HOST'],
                user=self.config['MYSQL_USER'],
                password=self.config['MYSQL_PASSWORD'],
                database=self.config['MYSQL_DATABASE']
            )
            return True
        except Error as e:
            logging.error(f"Database connection error: {e}")
            return False
    
    def disconnect(self):
        if self.connection and self.connection.is_connected():
            self.connection.close()
    
    def execute_query(self, query, params=None):
        cursor = self.connection.cursor()
        try:
            cursor.execute(query, params)
            self.connection.commit()
            return cursor.lastrowid
        except Error as e:
            logging.error(f"Database query error: {e}")
            self.connection.rollback()
            return None
        finally:
            cursor.close()
    
    def fetch_query(self, query, params=None):
        cursor = self.connection.cursor(dictionary=True)
        try:
            cursor.execute(query, params)
            return cursor.fetchall()
        except Error as e:
            logging.error(f"Database fetch error: {e}")
            return []
        finally:
            cursor.close()
    
    def fetch_one(self, query, params=None):
        cursor = self.connection.cursor(dictionary=True)
        try:
            cursor.execute(query, params)
            return cursor.fetchone()
        except Error as e:
            logging.error(f"Database fetch one error: {e}")
            return None
        finally:
            cursor.close()

# Global database instance
db = None

def init_db(app):
    global db
    db = Database(app.config)
    if db.connect():
        create_tables()
        insert_default_data()
        logging.info("Database initialized successfully")
    else:
        logging.error("Failed to initialize database")

def create_tables():
    global db
    
    # Users table
    db.execute_query("""
        CREATE TABLE IF NOT EXISTS users (
            id INT AUTO_INCREMENT PRIMARY KEY,
            email VARCHAR(255) UNIQUE NOT NULL,
            password_hash VARCHAR(255) NOT NULL,
            phone VARCHAR(20),
            user_type ENUM('admin', 'prestador', 'cliente') NOT NULL,
            nome VARCHAR(255) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            active BOOLEAN DEFAULT TRUE
        )
    """)
    
    # Admin Users table
    db.execute_query("""
        CREATE TABLE IF NOT EXISTS admin_users (
            id INT AUTO_INCREMENT PRIMARY KEY,
            email VARCHAR(255) UNIQUE NOT NULL,
            password_hash VARCHAR(255) NOT NULL,
            papel ENUM('admin', 'suporte', 'atendente') NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            active BOOLEAN DEFAULT TRUE
        )
    """)
    
    # Service Orders table
    db.execute_query("""
        CREATE TABLE IF NOT EXISTS ordens_servico (
            id INT AUTO_INCREMENT PRIMARY KEY,
            prestador_id INT NOT NULL,
            cliente_id INT NULL,
            cliente_phone VARCHAR(20),
            descricao TEXT NOT NULL,
            valor DECIMAL(10,2) NOT NULL,
            data_agendada DATETIME NOT NULL,
            plataforma_envio ENUM('whatsapp', 'telegram') NOT NULL,
            status ENUM('pendente', 'aceito', 'garantido', 'finalizado', 'cancelado', 'em_disputa') DEFAULT 'pendente',
            link_id VARCHAR(255) UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (prestador_id) REFERENCES users(id),
            FOREIGN KEY (cliente_id) REFERENCES users(id)
        )
    """)
    
    # Transactions table
    db.execute_query("""
        CREATE TABLE IF NOT EXISTS transacoes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            ordem_id INT NOT NULL,
            tipo ENUM('escrow', 'pagamento', 'taxa', 'penalidade') NOT NULL,
            valor DECIMAL(10,2) NOT NULL,
            descricao TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (ordem_id) REFERENCES ordens_servico(id)
        )
    """)
    
    # Configuration table
    db.execute_query("""
        CREATE TABLE IF NOT EXISTS configuracoes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            chave VARCHAR(255) UNIQUE NOT NULL,
            valor TEXT NOT NULL,
            descricao TEXT
        )
    """)

def insert_default_data():
    global db
    
    # Default admin user
    from werkzeug.security import generate_password_hash
    admin_hash = generate_password_hash('admin123')
    
    # Check if admin exists
    admin_exists = db.fetch_one("SELECT id FROM admin_users WHERE email = %s", ('admin@combinado.com',))
    if not admin_exists:
        db.execute_query("""
            INSERT INTO admin_users (email, password_hash, papel) 
            VALUES (%s, %s, %s)
        """, ('admin@combinado.com', admin_hash, 'admin'))
    
    # Default configurations
    configs = [
        ('taxa_transacao', '3.5', 'Taxa de transação em percentual'),
        ('taxa_penalidade_desistencia', '10.0', 'Taxa de penalidade por desistência em percentual'),
        ('taxa_contestacao', '15.0', 'Taxa de contestação em percentual'),
        ('carteira_plataforma', 'wallet_address_placeholder', 'Endereço da carteira da plataforma'),
        ('mensagem_cliente', 'Bem-vindo ao Combinado! Sua transação está protegida.', 'Mensagem padrão para clientes')
    ]
    
    for chave, valor, descricao in configs:
        existing = db.fetch_one("SELECT id FROM configuracoes WHERE chave = %s", (chave,))
        if not existing:
            db.execute_query("""
                INSERT INTO configuracoes (chave, valor, descricao) 
                VALUES (%s, %s, %s)
            """, (chave, valor, descricao))

# Database helper functions
def get_user_by_email(email):
    global db
    result = db.fetch_one("SELECT * FROM users WHERE email = %s AND active = TRUE", (email,))
    if result:
        return User(**result)
    return None

def get_user_by_id(user_id):
    global db
    result = db.fetch_one("SELECT * FROM users WHERE id = %s AND active = TRUE", (user_id,))
    if result:
        return User(**result)
    return None

def create_user(email, password, phone, user_type, nome):
    global db
    from werkzeug.security import generate_password_hash
    password_hash = generate_password_hash(password)
    
    user_id = db.execute_query("""
        INSERT INTO users (email, password_hash, phone, user_type, nome) 
        VALUES (%s, %s, %s, %s, %s)
    """, (email, password_hash, phone, user_type, nome))
    
    if user_id:
        return get_user_by_id(user_id)
    return None

def get_admin_by_email(email):
    global db
    result = db.fetch_one("SELECT * FROM admin_users WHERE email = %s AND active = TRUE", (email,))
    if result:
        return AdminUser(**result)
    return None

def create_ordem_servico(prestador_id, cliente_phone, descricao, valor, data_agendada, plataforma_envio):
    global db
    import uuid
    link_id = str(uuid.uuid4())
    
    ordem_id = db.execute_query("""
        INSERT INTO ordens_servico (prestador_id, cliente_phone, descricao, valor, data_agendada, plataforma_envio, link_id) 
        VALUES (%s, %s, %s, %s, %s, %s, %s)
    """, (prestador_id, cliente_phone, descricao, valor, data_agendada, plataforma_envio, link_id))
    
    if ordem_id:
        return get_ordem_by_id(ordem_id)
    return None

def get_ordem_by_id(ordem_id):
    global db
    result = db.fetch_one("SELECT * FROM ordens_servico WHERE id = %s", (ordem_id,))
    if result:
        return OrdemServico(**result)
    return None

def get_ordem_by_link(link_id):
    global db
    result = db.fetch_one("SELECT * FROM ordens_servico WHERE link_id = %s", (link_id,))
    if result:
        return OrdemServico(**result)
    return None

def get_orders_by_prestador(prestador_id):
    global db
    results = db.fetch_query("SELECT * FROM ordens_servico WHERE prestador_id = %s ORDER BY created_at DESC", (prestador_id,))
    return [OrdemServico(**row) for row in results]

def get_orders_by_cliente(cliente_id):
    global db
    results = db.fetch_query("SELECT * FROM ordens_servico WHERE cliente_id = %s ORDER BY created_at DESC", (cliente_id,))
    return [OrdemServico(**row) for row in results]

def update_ordem_status(ordem_id, status, cliente_id=None):
    global db
    if cliente_id:
        db.execute_query("UPDATE ordens_servico SET status = %s, cliente_id = %s WHERE id = %s", 
                        (status, cliente_id, ordem_id))
    else:
        db.execute_query("UPDATE ordens_servico SET status = %s WHERE id = %s", (status, ordem_id))

def create_transacao(ordem_id, tipo, valor, descricao):
    global db
    return db.execute_query("""
        INSERT INTO transacoes (ordem_id, tipo, valor, descricao) 
        VALUES (%s, %s, %s, %s)
    """, (ordem_id, tipo, valor, descricao))

def get_configuracao(chave):
    global db
    result = db.fetch_one("SELECT valor FROM configuracoes WHERE chave = %s", (chave,))
    return result['valor'] if result else None

def update_configuracao(chave, valor):
    global db
    db.execute_query("UPDATE configuracoes SET valor = %s WHERE chave = %s", (valor, chave))

def get_all_users():
    global db
    results = db.fetch_query("SELECT * FROM users ORDER BY created_at DESC")
    return [User(**row) for row in results]

def get_all_admin_users():
    global db
    results = db.fetch_query("SELECT * FROM admin_users ORDER BY created_at DESC")
    return [AdminUser(**row) for row in results]
