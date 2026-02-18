"""
اسکریپت برای پیدا کردن و نمایش مشکلات در views
"""

import os
import re

# مسیر فایل views
views_path = "ads/views.py"

print("🔍 در حال بررسی فایل ads/views.py...\n")

with open(views_path, 'r', encoding='utf-8') as f:
    content = f.read()
    lines = content.split('\n')

# پیدا کردن کلاس‌هایی که چند تا def post دارن
current_class = None
post_methods = {}

for i, line in enumerate(lines, 1):
    # پیدا کردن کلاس
    if line.strip().startswith('class '):
        current_class = line.strip().split('(')[0].replace('class ', '')
        post_methods[current_class] = []
    
    # پیدا کردن متد post
    if current_class and 'def post(self' in line:
        post_methods[current_class].append(i)

# نمایش کلاس‌هایی که بیش از یک post دارن
print("❌ مشکلات پیدا شده:\n")
has_problem = False

for class_name, line_numbers in post_methods.items():
    if len(line_numbers) > 1:
        has_problem = True
        print(f"⚠️  کلاس '{class_name}' دارای {len(line_numbers)} متد post است!")
        print(f"   خطوط: {', '.join(map(str, line_numbers))}")
        print(f"   راه حل: یکی از متدهای post را حذف کنید\n")

if not has_problem:
    print("✅ مشکلی پیدا نشد!")
else:
    print("\n" + "="*60)
    print("📝 برای حل مشکل:")
    print("   1. فایل ads/views.py را باز کنید")
    print("   2. به خطوط بالا بروید")
    print("   3. متد post تکراری را حذف کنید")
    print("="*60)