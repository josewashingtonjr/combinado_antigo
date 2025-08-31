import hashlib
import json
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from models import Configuracao

class SmartContractService:
    def __init__(self):
        self.contracts = {}  # In-memory storage for demo (would use blockchain in production)
        
    def get_blockchain_config(self):
        """Get blockchain configuration from database"""
        return {
            'network': Configuracao.get_config('blockchain_network', 'testnet'),
            'rpc_url': Configuracao.get_config('blockchain_rpc_url'),
            'contract_address': Configuracao.get_config('smart_contract_address'),
            'wallet_private_key': Configuracao.get_config('wallet_private_key')
        }
    
    def generate_contract_id(self, order_data):
        """Generate unique contract ID based on order data"""
        contract_string = f"{order_data['prestador_id']}{order_data['cliente_phone']}{order_data['valor']}{order_data['timestamp']}"
        return hashlib.sha256(contract_string.encode()).hexdigest()[:16]
    
    def create_escrow_contract(self, order, prestador, cliente_phone):
        """Create a smart contract for escrow"""
        try:
            contract_data = {
                'contract_id': self.generate_contract_id({
                    'prestador_id': order.prestador_id,
                    'cliente_phone': cliente_phone,
                    'valor': str(order.valor),
                    'timestamp': str(datetime.now())
                }),
                'order_id': order.id,
                'prestador_id': order.prestador_id,
                'prestador_name': prestador.nome,
                'prestador_wallet': f"wallet_{prestador.id}",  # Simulated wallet address
                'cliente_phone': cliente_phone,
                'cliente_wallet': f"client_{order.id}",  # Simulated client wallet
                'service_description': order.descricao,
                'amount': float(order.valor),
                'fee_percentage': float(Configuracao.get_config('taxa_transacao', '3.5')),
                'penalty_percentage': float(Configuracao.get_config('taxa_penalidade_desistencia', '10.0')),
                'created_at': datetime.now().isoformat(),
                'scheduled_date': order.data_agendada.isoformat(),
                'status': 'created',
                'milestones': {
                    'contract_created': {
                        'timestamp': datetime.now().isoformat(),
                        'completed': True
                    },
                    'client_accepted': {
                        'timestamp': None,
                        'completed': False
                    },
                    'payment_escrowed': {
                        'timestamp': None,
                        'completed': False
                    },
                    'service_started': {
                        'timestamp': None,
                        'completed': False
                    },
                    'service_completed': {
                        'timestamp': None,
                        'completed': False
                    },
                    'client_confirmed': {
                        'timestamp': None,
                        'completed': False
                    },
                    'payment_released': {
                        'timestamp': None,
                        'completed': False
                    }
                },
                'terms': {
                    'auto_release_hours': 72,  # Auto-release payment after 72 hours
                    'cancellation_allowed': True,
                    'dispute_resolution': True,
                    'platform_fee': True
                },
                'transaction_hash': f"0x{hashlib.sha256(str(order.id).encode()).hexdigest()[:40]}",  # Simulated TX hash
                'block_number': None,
                'gas_used': 21000  # Simulated gas usage
            }
            
            # Store contract (in production, this would be deployed to blockchain)
            self.contracts[contract_data['contract_id']] = contract_data
            
            logging.info(f"Smart contract created for order {order.id}: {contract_data['contract_id']}")
            return contract_data
            
        except Exception as e:
            logging.error(f"Error creating smart contract for order {order.id}: {e}")
            return None
    
    def accept_contract(self, contract_id):
        """Mark contract as accepted by client"""
        if contract_id not in self.contracts:
            return False, "Contract not found"
        
        contract = self.contracts[contract_id]
        
        if contract['status'] != 'created':
            return False, "Contract cannot be accepted in current status"
        
        # Update contract status
        contract['status'] = 'accepted'
        contract['milestones']['client_accepted'] = {
            'timestamp': datetime.now().isoformat(),
            'completed': True
        }
        
        # Simulate payment escrow
        contract['milestones']['payment_escrowed'] = {
            'timestamp': datetime.now().isoformat(),
            'completed': True
        }
        contract['status'] = 'escrowed'
        
        logging.info(f"Contract {contract_id} accepted and payment escrowed")
        return True, "Contract accepted successfully"
    
    def start_service(self, contract_id):
        """Mark service as started"""
        if contract_id not in self.contracts:
            return False, "Contract not found"
        
        contract = self.contracts[contract_id]
        
        if contract['status'] != 'escrowed':
            return False, "Service cannot be started - payment not escrowed"
        
        contract['status'] = 'in_progress'
        contract['milestones']['service_started'] = {
            'timestamp': datetime.now().isoformat(),
            'completed': True
        }
        
        logging.info(f"Service started for contract {contract_id}")
        return True, "Service started"
    
    def complete_service(self, contract_id):
        """Mark service as completed by prestador"""
        if contract_id not in self.contracts:
            return False, "Contract not found"
        
        contract = self.contracts[contract_id]
        
        if contract['status'] not in ['escrowed', 'in_progress']:
            return False, "Service cannot be completed in current status"
        
        contract['status'] = 'completed'
        contract['milestones']['service_completed'] = {
            'timestamp': datetime.now().isoformat(),
            'completed': True
        }
        
        # Set auto-release timer
        auto_release_time = datetime.now() + timedelta(hours=contract['terms']['auto_release_hours'])
        contract['auto_release_at'] = auto_release_time.isoformat()
        
        logging.info(f"Service completed for contract {contract_id}, auto-release at {auto_release_time}")
        return True, "Service marked as completed"
    
    def confirm_completion(self, contract_id):
        """Client confirms service completion"""
        if contract_id not in self.contracts:
            return False, "Contract not found"
        
        contract = self.contracts[contract_id]
        
        if contract['status'] != 'completed':
            return False, "Service not marked as completed"
        
        contract['status'] = 'confirmed'
        contract['milestones']['client_confirmed'] = {
            'timestamp': datetime.now().isoformat(),
            'completed': True
        }
        
        # Release payment
        return self.release_payment(contract_id)
    
    def release_payment(self, contract_id):
        """Release escrowed payment to prestador"""
        if contract_id not in self.contracts:
            return False, "Contract not found"
        
        contract = self.contracts[contract_id]
        
        if contract['status'] not in ['completed', 'confirmed']:
            return False, "Payment cannot be released in current status"
        
        # Calculate amounts
        total_amount = Decimal(str(contract['amount']))
        fee_percentage = Decimal(str(contract['fee_percentage']))
        fee_amount = (total_amount * fee_percentage / 100).quantize(Decimal('0.01'))
        prestador_amount = total_amount - fee_amount
        
        contract['status'] = 'completed_paid'
        contract['milestones']['payment_released'] = {
            'timestamp': datetime.now().isoformat(),
            'completed': True
        }
        
        contract['payment_breakdown'] = {
            'total_amount': float(total_amount),
            'platform_fee': float(fee_amount),
            'prestador_amount': float(prestador_amount)
        }
        
        logging.info(f"Payment released for contract {contract_id}: R$ {prestador_amount} to prestador, R$ {fee_amount} fee")
        return True, f"Payment released: R$ {prestador_amount:.2f}"
    
    def cancel_contract(self, contract_id, cancelled_by='client'):
        """Cancel contract with penalty calculation"""
        if contract_id not in self.contracts:
            return False, "Contract not found"
        
        contract = self.contracts[contract_id]
        
        if contract['status'] in ['completed_paid', 'cancelled']:
            return False, "Contract cannot be cancelled"
        
        penalty_amount = 0
        refund_amount = contract['amount']
        
        # Calculate penalty if service was accepted
        if contract['status'] in ['escrowed', 'in_progress', 'completed']:
            penalty_percentage = Decimal(str(contract['penalty_percentage']))
            penalty_amount = (Decimal(str(contract['amount'])) * penalty_percentage / 100).quantize(Decimal('0.01'))
            
            if cancelled_by == 'client':
                refund_amount = contract['amount'] - float(penalty_amount)
            elif cancelled_by == 'prestador':
                # Prestador pays penalty to client
                refund_amount = contract['amount'] + float(penalty_amount)
        
        contract['status'] = 'cancelled'
        contract['cancelled_by'] = cancelled_by
        contract['cancelled_at'] = datetime.now().isoformat()
        contract['penalty_amount'] = float(penalty_amount)
        contract['refund_amount'] = refund_amount
        
        logging.info(f"Contract {contract_id} cancelled by {cancelled_by}, penalty: R$ {penalty_amount}")
        return True, f"Contract cancelled. Penalty: R$ {penalty_amount:.2f}"
    
    def get_contract_status(self, contract_id):
        """Get current contract status and details"""
        if contract_id not in self.contracts:
            return None
        
        return self.contracts[contract_id]
    
    def check_auto_release(self):
        """Check for contracts that should auto-release payment"""
        current_time = datetime.now()
        released_contracts = []
        
        for contract_id, contract in self.contracts.items():
            if (contract['status'] == 'completed' and 
                'auto_release_at' in contract and 
                current_time >= datetime.fromisoformat(contract['auto_release_at'])):
                
                success, message = self.release_payment(contract_id)
                if success:
                    contract['auto_released'] = True
                    released_contracts.append(contract_id)
                    logging.info(f"Auto-released payment for contract {contract_id}")
        
        return released_contracts
    
    def get_contract_by_order_id(self, order_id):
        """Find contract by order ID"""
        for contract_id, contract in self.contracts.items():
            if contract['order_id'] == order_id:
                return contract_id, contract
        return None, None
    
    def get_network_status(self):
        """Get blockchain network status (simulated)"""
        config = self.get_blockchain_config()
        
        return {
            'network': config['network'],
            'status': 'connected' if config['rpc_url'] else 'not_configured',
            'block_height': 12345678,  # Simulated
            'gas_price': '20 gwei',  # Simulated
            'contracts_deployed': len(self.contracts)
        }

# Initialize smart contract service
smart_contract_service = SmartContractService()