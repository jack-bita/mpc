# Mauzo reads a period's sales, and one day's in the order they were made (SALE-17): one index for both, leading with
# `shop` (03 §9). No row changes, and the sale's triggers are left as they are. Django names people's and shops' latest
# migrations by itself, as a sale links to its side and to who made it.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("people", "0023_owners_hold_meals_record"),
        ("sales", "0001_sale_lines_and_allocations"),
        ("shops", "0010_closure"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="sale",
            index=models.Index(fields=["shop", "business_date", "occurred_at", "id"], name="sales_sale_by_day"),
        ),
    ]
