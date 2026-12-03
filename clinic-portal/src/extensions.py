from flask_login import LoginManager
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect


# بننشئ الأدوات هنا بدون ربطها بالتطبيق مباشرة.
# بعد كده نربطها في create_app().
db = SQLAlchemy()

login_manager = LoginManager()
migrate = Migrate()
csrf = CSRFProtect()
