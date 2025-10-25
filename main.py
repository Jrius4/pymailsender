from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel, EmailStr
from typing import List, Optional
import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import os
import logging
from contextlib import contextmanager
from datetime import datetime
from sqlalchemy import Column, DateTime, Integer, String, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s - %(message)s"
)
logger = logging.getLogger("pymailsender")

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///emails.db")
Base = declarative_base()


class Database:
    """Simple database helper around SQLAlchemy sessions."""

    def __init__(self, url: str):
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        self.engine = create_engine(url, echo=False, future=True, connect_args=connect_args)
        self._session_factory = sessionmaker(bind=self.engine, autoflush=False, autocommit=False, future=True)

    def create_tables(self):
        Base.metadata.create_all(bind=self.engine)

    @contextmanager
    def session(self):
        session = self._session_factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()


class DispatchedEmail(Base):
    __tablename__ = "dispatched_emails"

    id = Column(Integer, primary_key=True, index=True)
    subject = Column(String(255), nullable=False)
    recipients = Column(Text, nullable=False)
    cc = Column(Text, nullable=True)
    bcc = Column(Text, nullable=True)
    body = Column(Text, nullable=True)
    html_body = Column(Text, nullable=True)
    status = Column(String(50), nullable=False)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


# Email configuration class
class EmailConfig:
    """Email configuration manager using OOP principles"""
    
    def __init__(self):
        self.driver = os.getenv("MAIL_DRIVER", "smtp")
        self.host = os.getenv("MAIL_HOST", "smtp.example.com")
        self.port = int(os.getenv("MAIL_PORT", 465))
        self.username = os.getenv("MAIL_USERNAME", "info@dev.test")
        self.password = os.getenv("MAIL_PASSWORD", "q********")
        self.encryption = os.getenv("MAIL_ENCRYPTION", "ssl")
        self.from_address = os.getenv("MAIL_FROM_ADDRESS", "amhere@dev.test")
        self.from_name = os.getenv("MAIL_FROM_NAME", "My FAST APP")
    
    def validate_config(self) -> bool:
        """Validate email configuration"""
        required_fields = [self.host, self.username, self.password, self.from_address]
        return all(required_fields) and self.port > 0
    
    def display_config(self) -> dict:
        """Display configuration (masking sensitive data)"""
        return {
            "driver": self.driver,
            "host": self.host,
            "port": self.port,
            "username": self.username,
            "password": f"{self.password[:2]}******" if self.password else "None",
            "encryption": self.encryption,
            "from_address": self.from_address,
            "from_name": self.from_name
        }

# Email message class
class EmailMessage:
    """Email message builder using OOP principles"""
    
    def __init__(self):
        self.subject = ""
        self.recipients = []
        self.body = ""
        self.html_body = ""
        self.cc = []
        self.bcc = []
    
    def set_subject(self, subject: str) -> 'EmailMessage':
        self.subject = subject
        return self
    
    def set_recipients(self, recipients: List[str]) -> 'EmailMessage':
        self.recipients = recipients
        return self
    
    def set_body(self, body: str) -> 'EmailMessage':
        self.body = body
        return self
    
    def set_html_body(self, html_body: str) -> 'EmailMessage':
        self.html_body = html_body
        return self
    
    def add_cc(self, cc_recipients: List[str]) -> 'EmailMessage':
        self.cc.extend(cc_recipients)
        return self
    
    def add_bcc(self, bcc_recipients: List[str]) -> 'EmailMessage':
        self.bcc.extend(bcc_recipients)
        return self
    
    def build_message(self, from_address: str, from_name: str) -> MIMEMultipart:
        """Build MIME message"""
        message = MIMEMultipart("alternative")
        message["Subject"] = self.subject
        message["From"] = f"{from_name} <{from_address}>"
        message["To"] = ", ".join(self.recipients)
        
        if self.cc:
            message["Cc"] = ", ".join(self.cc)
        
        # Add body parts
        if self.body:
            message.attach(MIMEText(self.body, "plain"))
        
        if self.html_body:
            message.attach(MIMEText(self.html_body, "html"))
        elif self.body:
            # If no HTML body, use plain text as HTML
            message.attach(MIMEText(self.body, "html"))
        
        return message

# Email service class
class EmailService:
    """Email service handler using OOP principles"""
    
    def __init__(self, config: EmailConfig, database: Database):
        self.config = config
        self.database = database
        self._validate_config()
    
    def _validate_config(self):
        """Validate configuration on initialization"""
        if not self.config.validate_config():
            missing_fields = []
            if not self.config.host: missing_fields.append("MAIL_HOST")
            if not self.config.username: missing_fields.append("MAIL_USERNAME")
            if not self.config.password: missing_fields.append("MAIL_PASSWORD")
            if not self.config.from_address: missing_fields.append("MAIL_FROM_ADDRESS")
            
            raise ValueError(
                f"Invalid email configuration. Missing or invalid fields: {', '.join(missing_fields)}"
            )
    
    def _create_smtp_connection(self) -> smtplib.SMTP:
        """Create SMTP connection based on encryption type"""
        try:
            logger.debug("Creating SMTP connection to %s:%s with encryption=%s", self.config.host, self.config.port, self.config.encryption)
            if self.config.encryption == "ssl":
                context = ssl.create_default_context()
                server = smtplib.SMTP_SSL(self.config.host, self.config.port, context=context)
            else:
                server = smtplib.SMTP(self.config.host, self.config.port)
                if self.config.encryption == "tls":
                    server.starttls()
            
            return server
        except Exception as e:
            logger.exception("Failed to establish SMTP connection")
            raise ConnectionError(f"Failed to connect to SMTP server: {str(e)}") from e
    
    def send_email(self, email_message: EmailMessage) -> bool:
        """Send email synchronously"""
        server = None
        dispatch_status = "sent"
        error_message: Optional[str] = None
        try:
            # Build message
            message = email_message.build_message(
                self.config.from_address, 
                self.config.from_name
            )
            
            # Get all recipients
            all_recipients = email_message.recipients + email_message.cc + email_message.bcc
            
            # Create connection and send
            server = self._create_smtp_connection()
            server.login(self.config.username, self.config.password)
            server.send_message(message, to_addrs=all_recipients)
            
            logger.info("Email sent successfully to %s recipients", len(all_recipients))
            return True
            
        except smtplib.SMTPAuthenticationError:
            dispatch_status = "auth_failed"
            error_message = "SMTP authentication failed. Check username and password."
            logger.error("SMTP authentication failed for user %s", self.config.username)
            return False
        except smtplib.SMTPException as e:
            dispatch_status = "smtp_error"
            error_message = str(e)
            logger.exception("SMTP error while sending email")
            return False
        except Exception as e:
            dispatch_status = "error"
            error_message = str(e)
            logger.exception("Unexpected error while sending email")
            return False
        finally:
            if server:
                try:
                    server.quit()
                except Exception:
                    logger.debug("Error while closing SMTP server", exc_info=True)
            self._persist_email(email_message, dispatch_status, error_message)
    
    async def send_email_async(self, email_message: EmailMessage) -> bool:
        """Send email asynchronously (wrapper for background tasks)"""
        return self.send_email(email_message)

    def _persist_email(self, email_message: EmailMessage, status: str, error_message: Optional[str]):
        """Persist email dispatch outcome to the database."""
        try:
            with self.database.session() as session:
                record = DispatchedEmail(
                    subject=email_message.subject,
                    recipients=", ".join(email_message.recipients),
                    cc=", ".join(email_message.cc),
                    bcc=", ".join(email_message.bcc),
                    body=email_message.body,
                    html_body=email_message.html_body,
                    status=status,
                    error_message=error_message
                )
                session.add(record)
        except Exception:
            logger.exception("Failed to persist dispatched email record")

# Pydantic models for API
class EmailRequest(BaseModel):
    to: List[EmailStr]
    subject: str
    body: str
    html_body: Optional[str] = None
    cc: Optional[List[EmailStr]] = None
    bcc: Optional[List[EmailStr]] = None

class EmailResponse(BaseModel):
    success: bool
    message: str
    email_id: Optional[str] = None

class ConfigResponse(BaseModel):
    success: bool
    config: dict
    message: str

# FastAPI application
class EmailDispatchApp:
    """FastAPI application manager using OOP principles"""
    
    def __init__(self):
        self.app = FastAPI(
            title="Email Dispatch API",
            description="A FastAPI application for dispatching emails with .env configuration",
            version="1.0.0"
        )
        
        # Initialize configuration and services
        self.email_config = EmailConfig()
        self.database = Database(DATABASE_URL)
        self.database.create_tables()
        self.email_service = EmailService(self.email_config, self.database)
        
        self._setup_routes()
        self._print_startup_info()
    
    def _print_startup_info(self):
        """Print configuration info on startup"""
        logger.info("=" * 50)
        logger.info("Email Dispatch API Starting Up...")
        logger.info("=" * 50)
        logger.info("Configuration loaded from .env file:")
        config_display = self.email_config.display_config()
        for key, value in config_display.items():
            logger.info("  %s: %s", key, value)
        logger.info("=" * 50)
    
    def _setup_routes(self):
        """Setup API routes"""
        
        @self.app.get("/")
        async def root():
            return {
                "message": "Email Dispatch API is running",
                "docs": "/docs",
                "config_check": "/config"
            }
        
        @self.app.get("/health")
        async def health_check():
            return {
                "status": "healthy", 
                "service": "email_dispatch",
                "config_valid": self.email_config.validate_config()
            }
        
        @self.app.get("/config", response_model=ConfigResponse)
        async def get_config():
            """Get current email configuration (sensitive data masked)"""
            return ConfigResponse(
                success=True,
                config=self.email_config.display_config(),
                message="Configuration loaded successfully"
            )
        
        @self.app.post("/send-email", response_model=EmailResponse)
        async def send_email(
            email_request: EmailRequest,
            background_tasks: BackgroundTasks
        ):
            """Send email endpoint"""
            try:
                # Build email message
                email_message = EmailMessage()
                email_message.set_subject(email_request.subject)
                email_message.set_recipients(email_request.to)
                email_message.set_body(email_request.body)
                
                if email_request.html_body:
                    email_message.set_html_body(email_request.html_body)
                
                if email_request.cc:
                    email_message.add_cc(email_request.cc)
                
                if email_request.bcc:
                    email_message.add_bcc(email_request.bcc)
                
                # Send email in background
                background_tasks.add_task(
                    self.email_service.send_email,
                    email_message
                )
                
                return EmailResponse(
                    success=True,
                    message="Email queued for sending",
                    email_id=f"email_{hash(str(email_request))}"
                )
                
            except Exception as e:
                logger.exception("Failed to queue email for %s", email_request.to)
                raise HTTPException(
                    status_code=500, 
                    detail=f"Failed to queue email: {str(e)}"
                )
        
        @self.app.post("/send-email-sync", response_model=EmailResponse)
        async def send_email_sync(email_request: EmailRequest):
            """Send email synchronously (for testing)"""
            try:
                # Build email message
                email_message = EmailMessage()
                email_message.set_subject(email_request.subject)
                email_message.set_recipients(email_request.to)
                email_message.set_body(email_request.body)
                
                if email_request.html_body:
                    email_message.set_html_body(email_request.html_body)
                
                if email_request.cc:
                    email_message.add_cc(email_request.cc)
                
                if email_request.bcc:
                    email_message.add_bcc(email_request.bcc)
                
                # Send email synchronously
                success = self.email_service.send_email(email_message)
                
                if success:
                    return EmailResponse(
                        success=True,
                        message="Email sent successfully",
                        email_id=f"email_{hash(str(email_request))}"
                    )
                else:
                    return EmailResponse(
                        success=False,
                        message="Failed to send email"
                    )
                    
            except Exception as e:
                logger.exception("Failed to send email synchronously for %s", email_request.to)
                raise HTTPException(
                    status_code=500, 
                    detail=f"Failed to send email: {str(e)}"
                )

# Main application instance
app_instance = EmailDispatchApp()
app = app_instance.app

if __name__ == "__main__":
    import uvicorn
    
    # Run the application
    uvicorn.run(
        "main:app",  # if saving as main.py
        host="0.0.0.0",
        port=8000,
        reload=True
    )
