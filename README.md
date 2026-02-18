# سیستم مدیریت آگهی‌های نیازمندی

این پروژه یک API کامل برای مدیریت آگهی‌های نیازمندی، تخصیص پیمانکار و برنامه‌ریزی کاری است.

## 🚀 راه‌اندازی پروژه

### 1. نصب پکیج‌ها
pip install -r requirements.txt

### 2. اجرای Migration
python manage.py makemigrations
python manage.py migrate

### 3. ایجاد دسترسی‌ها و نقش‌های پایه
python manage.py setup_permissions

### 4. ساخت Superuser
python manage.py createsuperuser

### 5. اجرای سرور
python manage.py runserver

## 📚 مستندات API (Swagger)

بعد از اجرای سرور، مستندات کامل API در آدرس زیر قابل مشاهده است:

**🔗 [http://127.0.0.1:8000/api/docs/](http://127.0.0.1:8000/api/docs/)**
