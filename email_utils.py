import smtplib
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
import os
from datetime import datetime

class EmailService:
    def __init__(self):
        # Email configuration (would be moved to environment variables in production)
        self.smtp_server = os.environ.get('SMTP_SERVER', 'smtp.gmail.com')
        self.smtp_port = int(os.environ.get('SMTP_PORT', '587'))
        self.email_user = os.environ.get('EMAIL_USER', '')
        self.email_password = os.environ.get('EMAIL_PASSWORD', '')
        self.from_name = "Combinado Platform"
        
    def send_email(self, to_email, subject, html_content, text_content=None):
        """Send email with HTML content"""
        try:
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = f"{self.from_name} <{self.email_user}>"
            msg['To'] = to_email
            
            # Create text and HTML parts
            if text_content:
                text_part = MIMEText(text_content, 'plain', 'utf-8')
                msg.attach(text_part)
            
            html_part = MIMEText(html_content, 'html', 'utf-8')
            msg.attach(html_part)
            
            # Connect to server and send email
            server = smtplib.SMTP(self.smtp_server, self.smtp_port)
            server.starttls()
            server.login(self.email_user, self.email_password)
            server.send_message(msg)
            server.quit()
            
            logging.info(f"Email sent successfully to {to_email}")
            return True
            
        except Exception as e:
            logging.error(f"Failed to send email to {to_email}: {e}")
            return False
    
    def send_order_notification(self, order, prestador, cliente_email, client_link):
        """Send notification when order is created"""
        subject = f"Nova Ordem de Serviço - {prestador.nome}"
        
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <style>
                body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
                .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                .header {{ background: #0d6efd; color: white; padding: 20px; text-align: center; }}
                .content {{ padding: 20px; background: #f8f9fa; }}
                .order-details {{ background: white; padding: 15px; margin: 15px 0; border-radius: 8px; }}
                .button {{ background: #198754; color: white; padding: 12px 24px; text-decoration: none; border-radius: 5px; display: inline-block; margin: 10px 0; }}
                .footer {{ text-align: center; color: #666; font-size: 12px; margin-top: 20px; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h1>🤝 Combinado</h1>
                    <p>Você recebeu uma nova ordem de serviço!</p>
                </div>
                
                <div class="content">
                    <h2>Detalhes da Ordem de Serviço</h2>
                    
                    <div class="order-details">
                        <p><strong>Prestador:</strong> {prestador.nome}</p>
                        <p><strong>Serviço:</strong> {order.descricao}</p>
                        <p><strong>Valor:</strong> R$ {order.valor:.2f}</p>
                        <p><strong>Data Agendada:</strong> {order.data_agendada.strftime('%d/%m/%Y às %H:%M')}</p>
                        <p><strong>Telefone para contato:</strong> {prestador.phone or 'Não informado'}</p>
                    </div>
                    
                    <h3>🔒 Pagamento Protegido</h3>
                    <p>Seu pagamento ficará seguro conosco até que o serviço seja concluído satisfatoriamente. 
                    Você só paga quando confirmar que tudo foi feito conforme combinado.</p>
                    
                    <p><strong>Para aceitar este serviço, clique no link abaixo:</strong></p>
                    <a href="{client_link}" class="button">Visualizar e Aceitar Serviço</a>
                    
                    <h3>📋 Como funciona:</h3>
                    <ol>
                        <li>Clique no link acima para ver todos os detalhes</li>
                        <li>Se concordar, aceite o serviço na plataforma</li>
                        <li>Seu pagamento ficará garantido até a conclusão</li>
                        <li>Após o serviço, confirme para liberar o pagamento</li>
                    </ol>
                    
                    <p><em>Este link é válido e seguro. Se você não solicitou este serviço, 
                    pode ignorar este email.</em></p>
                </div>
                
                <div class="footer">
                    <p>Combinado - Plataforma de Garantia de Pagamentos</p>
                    <p>Este é um email automático, não responda.</p>
                </div>
            </div>
        </body>
        </html>
        """
        
        text_content = f"""
        COMBINADO - Nova Ordem de Serviço
        
        Você recebeu uma nova ordem de serviço de {prestador.nome}
        
        Detalhes:
        - Serviço: {order.descricao}
        - Valor: R$ {order.valor:.2f}
        - Data: {order.data_agendada.strftime('%d/%m/%Y às %H:%M')}
        
        Para aceitar, acesse: {client_link}
        
        Seu pagamento ficará protegido até a conclusão do serviço.
        """
        
        return self.send_email(cliente_email, subject, html_content, text_content)
    
    def send_order_accepted_notification(self, order, prestador_email):
        """Send notification when order is accepted"""
        subject = f"Ordem #{order.id} foi aceita pelo cliente!"
        
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <style>
                body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
                .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                .header {{ background: #198754; color: white; padding: 20px; text-align: center; }}
                .content {{ padding: 20px; background: #f8f9fa; }}
                .success {{ background: #d1edff; padding: 15px; margin: 15px 0; border-radius: 8px; border-left: 5px solid #198754; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h1>✅ Parabéns!</h1>
                    <p>Sua ordem de serviço foi aceita</p>
                </div>
                
                <div class="content">
                    <div class="success">
                        <h3>Ordem #{order.id} aceita com sucesso!</h3>
                        <p><strong>Serviço:</strong> {order.descricao}</p>
                        <p><strong>Valor:</strong> R$ {order.valor:.2f}</p>
                        <p><strong>Data:</strong> {order.data_agendada.strftime('%d/%m/%Y às %H:%M')}</p>
                    </div>
                    
                    <h3>💰 Pagamento Garantido</h3>
                    <p>O cliente aceitou sua proposta e o pagamento está agora garantido em nossa plataforma. 
                    Você pode executar o serviço com segurança.</p>
                    
                    <h3>📅 Próximos Passos:</h3>
                    <ol>
                        <li>Entre em contato com o cliente para confirmar detalhes</li>
                        <li>Execute o serviço na data agendada</li>
                        <li>Após conclusão, finalize o serviço na plataforma</li>
                        <li>Receba seu pagamento automaticamente</li>
                    </ol>
                    
                    <p><strong>Lembre-se:</strong> Uma taxa de 3,5% será descontada do valor total 
                    para cobrir os custos da plataforma.</p>
                </div>
            </div>
        </body>
        </html>
        """
        
        return self.send_email(prestador_email, subject, html_content)
    
    def send_service_completed_notification(self, order, cliente_email, prestador):
        """Send notification when service is completed"""
        subject = f"Serviço concluído - Confirme o pagamento"
        
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <style>
                body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
                .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                .header {{ background: #ffc107; color: #212529; padding: 20px; text-align: center; }}
                .content {{ padding: 20px; background: #f8f9fa; }}
                .warning {{ background: #fff3cd; padding: 15px; margin: 15px 0; border-radius: 8px; border-left: 5px solid #ffc107; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h1>🎯 Serviço Concluído</h1>
                    <p>Confirme se tudo foi executado corretamente</p>
                </div>
                
                <div class="content">
                    <div class="warning">
                        <h3>O prestador finalizou o serviço #{order.id}</h3>
                        <p><strong>Prestador:</strong> {prestador.nome}</p>
                        <p><strong>Serviço:</strong> {order.descricao}</p>
                        <p><strong>Valor:</strong> R$ {order.valor:.2f}</p>
                    </div>
                    
                    <h3>⚠️ Ação Necessária</h3>
                    <p>O prestador marcou o serviço como concluído. Agora você precisa confirmar 
                    se tudo foi executado satisfatoriamente para liberar o pagamento.</p>
                    
                    <h3>🔍 O que fazer:</h3>
                    <ol>
                        <li>Verifique se o serviço foi executado conforme combinado</li>
                        <li>Acesse sua conta na plataforma Combinado</li>
                        <li>Confirme a conclusão para liberar o pagamento</li>
                        <li>Ou reporte problemas se algo não estiver correto</li>
                    </ol>
                    
                    <p><strong>Importante:</strong> Se você não tomar nenhuma ação em 72 horas, 
                    o pagamento será liberado automaticamente.</p>
                </div>
            </div>
        </body>
        </html>
        """
        
        return self.send_email(cliente_email, subject, html_content)

# Initialize email service
email_service = EmailService()