import requests
import json
import logging
from models import Configuracao

class MessagingService:
    def __init__(self):
        self.whatsapp_api_url = "https://graph.facebook.com/v17.0"
        self.telegram_api_url = "https://api.telegram.org/bot"
    
    def get_whatsapp_config(self):
        """Get WhatsApp configuration from database"""
        return {
            'phone_id': Configuracao.get_config('whatsapp_phone_id'),
            'access_token': Configuracao.get_config('whatsapp_access_token'),
            'business_id': Configuracao.get_config('whatsapp_business_id')
        }
    
    def get_telegram_config(self):
        """Get Telegram configuration from database"""
        return {
            'bot_token': Configuracao.get_config('telegram_bot_token'),
            'bot_username': Configuracao.get_config('telegram_bot_username')
        }
    
    def format_phone_number(self, phone):
        """Format phone number for WhatsApp (remove formatting, add country code if needed)"""
        # Remove all non-digits
        clean_phone = ''.join(filter(str.isdigit, phone))
        
        # Add Brazil country code if not present
        if len(clean_phone) == 11 and not clean_phone.startswith('55'):
            clean_phone = '55' + clean_phone
        elif len(clean_phone) == 10 and not clean_phone.startswith('55'):
            clean_phone = '55' + clean_phone
            
        return clean_phone
    
    def create_order_message(self, order, prestador, client_link):
        """Create formatted message for order notification"""
        message = f"""🤝 *Combinado - Nova Ordem de Serviço*

👤 *Prestador:* {prestador.nome}
📋 *Serviço:* {order.descricao}
💰 *Valor:* R$ {float(order.valor):.2f}
📅 *Data:* {order.data_agendada.strftime('%d/%m/%Y às %H:%M')}

🔒 *Pagamento Protegido*
Seu pagamento ficará seguro até que o serviço seja concluído satisfatoriamente.

📱 *Para aceitar este serviço:*
{client_link}

✅ *Como funciona:*
1. Clique no link acima
2. Revise os detalhes do serviço
3. Se concordar, aceite na plataforma
4. Seu pagamento fica garantido
5. Após conclusão, confirme para liberar

_Este é um serviço do Combinado - Plataforma de Garantia de Pagamentos_"""
        
        return message
    
    def send_whatsapp_message(self, phone, message):
        """Send message via WhatsApp Business API"""
        config = self.get_whatsapp_config()
        
        if not all([config['phone_id'], config['access_token']]):
            logging.error("WhatsApp not configured properly")
            return False
        
        formatted_phone = self.format_phone_number(phone)
        
        headers = {
            'Authorization': f'Bearer {config["access_token"]}',
            'Content-Type': 'application/json'
        }
        
        payload = {
            'messaging_product': 'whatsapp',
            'to': formatted_phone,
            'type': 'text',
            'text': {
                'preview_url': True,
                'body': message
            }
        }
        
        try:
            url = f"{self.whatsapp_api_url}/{config['phone_id']}/messages"
            response = requests.post(url, headers=headers, json=payload, timeout=30)
            
            if response.status_code == 200:
                logging.info(f"WhatsApp message sent successfully to {phone}")
                return True
            else:
                logging.error(f"WhatsApp API error: {response.status_code} - {response.text}")
                return False
                
        except Exception as e:
            logging.error(f"Error sending WhatsApp message: {e}")
            return False
    
    def send_telegram_message(self, chat_id, message):
        """Send message via Telegram Bot API"""
        config = self.get_telegram_config()
        
        if not config['bot_token']:
            logging.error("Telegram bot not configured properly")
            return False
        
        url = f"{self.telegram_api_url}{config['bot_token']}/sendMessage"
        
        payload = {
            'chat_id': chat_id,
            'text': message,
            'parse_mode': 'Markdown',
            'disable_web_page_preview': False
        }
        
        try:
            response = requests.post(url, json=payload, timeout=30)
            
            if response.status_code == 200:
                logging.info(f"Telegram message sent successfully to {chat_id}")
                return True
            else:
                logging.error(f"Telegram API error: {response.status_code} - {response.text}")
                return False
                
        except Exception as e:
            logging.error(f"Error sending Telegram message: {e}")
            return False
    
    def send_order_notification(self, order, prestador, client_phone, client_link, platform='whatsapp'):
        """Send order notification to client via specified platform"""
        message = self.create_order_message(order, prestador, client_link)
        
        if platform == 'whatsapp':
            return self.send_whatsapp_message(client_phone, message)
        elif platform == 'telegram':
            # For Telegram, we would need the chat_id instead of phone
            # This would require the client to have interacted with the bot first
            logging.warning("Telegram integration requires chat_id, not phone number")
            return False
        else:
            logging.error(f"Unsupported platform: {platform}")
            return False
    
    def create_service_status_message(self, order, prestador, status_type):
        """Create message for service status updates"""
        status_messages = {
            'accepted': f"""✅ *Serviço Aceito!*

Sua ordem #{order.id} foi aceita pelo prestador.

👤 *Prestador:* {prestador.nome}
📋 *Serviço:* {order.descricao}
💰 *Valor:* R$ {float(order.valor):.2f}
📅 *Data:* {order.data_agendada.strftime('%d/%m/%Y às %H:%M')}

🔒 Pagamento garantido na plataforma!
O prestador já pode executar o serviço com segurança.""",

            'completed': f"""🎯 *Serviço Concluído*

O prestador finalizou sua ordem #{order.id}.

👤 *Prestador:* {prestador.nome}
📋 *Serviço:* {order.descricao}
💰 *Valor:* R$ {float(order.valor):.2f}

⚠️ *Ação necessária:*
Acesse a plataforma para confirmar se tudo foi executado corretamente e liberar o pagamento.

⏰ Se não houver ação em 72h, o pagamento será liberado automaticamente.""",

            'cancelled': f"""❌ *Serviço Cancelado*

Sua ordem #{order.id} foi cancelada.

👤 *Prestador:* {prestador.nome}
📋 *Serviço:* {order.descricao}

Se houve cobrança, o reembolso será processado automaticamente."""
        }
        
        return status_messages.get(status_type, "Status do serviço atualizado.")
    
    def send_status_update(self, order, prestador, client_phone, status_type, platform='whatsapp'):
        """Send status update notification to client"""
        message = self.create_service_status_message(order, prestador, status_type)
        
        if platform == 'whatsapp':
            return self.send_whatsapp_message(client_phone, message)
        elif platform == 'telegram':
            logging.warning("Telegram integration requires chat_id, not phone number")
            return False
        else:
            return False
    
    def test_whatsapp_connection(self):
        """Test WhatsApp API connection"""
        config = self.get_whatsapp_config()
        
        if not all([config['phone_id'], config['access_token']]):
            return False, "Configuração incompleta"
        
        headers = {
            'Authorization': f'Bearer {config["access_token"]}',
            'Content-Type': 'application/json'
        }
        
        try:
            url = f"{self.whatsapp_api_url}/{config['phone_id']}"
            response = requests.get(url, headers=headers, timeout=10)
            
            if response.status_code == 200:
                return True, "Conexão OK"
            else:
                return False, f"Erro: {response.status_code}"
                
        except Exception as e:
            return False, f"Erro de conexão: {str(e)}"
    
    def test_telegram_connection(self):
        """Test Telegram Bot API connection by sending a test message"""
        config = self.get_telegram_config()
        
        if not config['bot_token']:
            return False, "Token não configurado"
        
        try:
            # First, get bot info
            url = f"{self.telegram_api_url}{config['bot_token']}/getMe"
            response = requests.get(url, timeout=10)
            
            if response.status_code != 200:
                return False, f"Erro na conexão: {response.status_code}"
            
            bot_info = response.json()
            if not bot_info.get('ok'):
                return False, "Token inválido"
            
            bot_name = bot_info['result'].get('username', 'Unknown')
            bot_id = bot_info['result'].get('id')
            
            # Try to send a test message to the bot owner/admin
            # We'll send it to a test chat or use the updates to find a chat
            test_message = f"""🤖 *TESTE DO BOT TELEGRAM*

✅ Bot: @{bot_name}
🆔 ID: {bot_id}
📅 Testado em: {self.get_current_datetime()}

Este é um teste automático da plataforma Combinado para verificar se o bot está funcionando corretamente.

_Se você recebeu esta mensagem, o bot está configurado e operacional!_"""

            # Get recent updates to find a chat ID to send test to
            updates_url = f"{self.telegram_api_url}{config['bot_token']}/getUpdates?limit=1"
            updates_response = requests.get(updates_url, timeout=10)
            
            chat_id = None
            if updates_response.status_code == 200:
                updates_data = updates_response.json()
                if updates_data.get('ok') and updates_data.get('result'):
                    # Get the most recent chat ID
                    for update in updates_data['result']:
                        if 'message' in update:
                            chat_id = update['message']['chat']['id']
                            break
                        elif 'callback_query' in update:
                            chat_id = update['callback_query']['from']['id']
                            break
            
            if not chat_id:
                # If no chat found, return success but note that no test message was sent
                return True, f"Bot @{bot_name} está ativo, mas nenhum chat disponível para teste"
            
            # Send test message
            send_url = f"{self.telegram_api_url}{config['bot_token']}/sendMessage"
            send_payload = {
                'chat_id': chat_id,
                'text': test_message,
                'parse_mode': 'Markdown'
            }
            
            send_response = requests.post(send_url, json=send_payload, timeout=10)
            
            if send_response.status_code == 200:
                return True, f"✅ Mensagem de teste enviada com sucesso para @{bot_name}!"
            else:
                return True, f"Bot @{bot_name} ativo, mas erro ao enviar teste: {send_response.status_code}"
                
        except Exception as e:
            return False, f"Erro de conexão: {str(e)}"
    
    def get_current_datetime(self):
        """Get current datetime formatted for Brazil timezone"""
        from datetime import datetime
        return datetime.now().strftime('%d/%m/%Y às %H:%M')

# Initialize messaging service
messaging_service = MessagingService()