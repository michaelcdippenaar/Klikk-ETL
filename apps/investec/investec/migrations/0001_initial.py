from django.db import migrations, models
import django.db.models.deletion
import uuid


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="DimCurrency",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField(max_length=8, unique=True)),
            ],
        ),
        migrations.CreateModel(
            name="DimInstrument",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("instrument_description", models.CharField(max_length=512)),
                ("share_code", models.CharField(blank=True, db_index=True, default="", max_length=32)),
                ("region", models.CharField(blank=True, default="", max_length=64)),
                ("asset_type", models.CharField(blank=True, default="", max_length=64)),
                ("industry", models.CharField(blank=True, default="", max_length=128)),
            ],
        ),
        migrations.CreateModel(
            name="DimMonth",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("year", models.IntegerField()),
                ("month", models.IntegerField()),
                ("year_month", models.CharField(max_length=7)),
            ],
        ),
        migrations.CreateModel(
            name="InvestecUploadedFile",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                (
                    "file_type",
                    models.CharField(
                        choices=[
                            ("holdings", "Holdings"),
                            ("monthly_share_values", "Monthly Share Values"),
                            ("transaction_history", "Transaction History"),
                        ],
                        max_length=64,
                    ),
                ),
                ("original_name", models.CharField(blank=True, default="", max_length=512)),
                ("file", models.FileField(upload_to="uploads/investec/")),
                (
                    "status",
                    models.CharField(
                        choices=[("pending", "Pending"), ("processed", "Processed"), ("failed", "Failed")],
                        default="pending",
                        max_length=32,
                    ),
                ),
                ("error", models.TextField(blank=True, default="")),
                ("rows_read", models.IntegerField(default=0)),
                ("rows_inserted", models.IntegerField(default=0)),
                ("rows_skipped", models.IntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("processed_at", models.DateTimeField(blank=True, null=True)),
            ],
        ),
        migrations.CreateModel(
            name="ListedShareTransactions",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("txn_date", models.DateField()),
                ("action", models.CharField(max_length=64)),
                ("description", models.TextField(blank=True, default="")),
                ("trade_qty", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("trade_price_cents", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("value", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("raw", models.JSONField(default=dict)),
                ("row_hash", models.CharField(max_length=64, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "currency",
                    models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to="investec.dimcurrency"),
                ),
                (
                    "instrument",
                    models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to="investec.diminstrument"),
                ),
                (
                    "uploaded_file",
                    models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="transaction_facts", to="investec.investecuploadedfile"),
                ),
            ],
        ),
        migrations.CreateModel(
            name="FactHoldingsSnapshot",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("quantity", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("pending_qty", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("demat_qty", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("reference_unit_cost", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("reference_cost", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("reference_price", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("reference_value", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("base_unit_cost", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("base_cost", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("base_price", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("base_value", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("exchange_rate", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("profit_loss", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("asset_class_pct", models.DecimalField(blank=True, decimal_places=6, max_digits=12, null=True)),
                ("portfolio_pct", models.DecimalField(blank=True, decimal_places=6, max_digits=12, null=True)),
                ("yield_pct", models.DecimalField(blank=True, decimal_places=6, max_digits=12, null=True)),
                ("annual_income", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("raw", models.JSONField(default=dict)),
                ("row_hash", models.CharField(db_index=True, max_length=64)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("currency", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="investec.dimcurrency")),
                ("instrument", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="investec.diminstrument")),
                ("month", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="investec.dimmonth")),
                (
                    "uploaded_file",
                    models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="holdings_facts", to="investec.investecuploadedfile"),
                ),
            ],
        ),
        migrations.CreateModel(
            name="FactMonthlyShareValue",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("total_quantity", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("total_value", models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True)),
                ("share_name", models.CharField(blank=True, default="", max_length=512)),
                ("raw", models.JSONField(default=dict)),
                ("row_hash", models.CharField(db_index=True, max_length=64)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("currency", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="investec.dimcurrency")),
                ("instrument", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="investec.diminstrument")),
                ("month", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="investec.dimmonth")),
                (
                    "uploaded_file",
                    models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="monthly_value_facts", to="investec.investecuploadedfile"),
                ),
            ],
        ),
        migrations.AddIndex(
            model_name="listedsharetransactions",
            index=models.Index(fields=["txn_date"], name="investec_lis_txn_dat_7c9b0f_idx"),
        ),
        migrations.AddIndex(
            model_name="listedsharetransactions",
            index=models.Index(fields=["action", "txn_date"], name="investec_lis_action_988c77_idx"),
        ),
        migrations.AddIndex(
            model_name="factholdingssnapshot",
            index=models.Index(fields=["month"], name="investec_fac_month_44f4fa_idx"),
        ),
        migrations.AddIndex(
            model_name="factholdingssnapshot",
            index=models.Index(fields=["instrument"], name="investec_fac_instru_9e2fdb_idx"),
        ),
        migrations.AddIndex(
            model_name="factmonthlysharevalue",
            index=models.Index(fields=["month"], name="investec_mon_month_8b8c18_idx"),
        ),
        migrations.AddIndex(
            model_name="factmonthlysharevalue",
            index=models.Index(fields=["instrument"], name="investec_mon_instru_91116f_idx"),
        ),
        migrations.AddConstraint(
            model_name="dimmonth",
            constraint=models.UniqueConstraint(fields=("year", "month"), name="uq_dimmonth_year_month"),
        ),
        migrations.AddConstraint(
            model_name="dimmonth",
            constraint=models.UniqueConstraint(fields=("year_month",), name="uq_dimmonth_yearmonth"),
        ),
        migrations.AddConstraint(
            model_name="diminstrument",
            constraint=models.UniqueConstraint(
                condition=~models.Q(share_code=""),
                fields=("share_code",),
                name="uq_diminstrument_sharecode_nonblank",
            ),
        ),
        migrations.AddConstraint(
            model_name="factholdingssnapshot",
            constraint=models.UniqueConstraint(fields=("month", "instrument", "currency", "row_hash"), name="uq_holdings_dedupe"),
        ),
        migrations.AddConstraint(
            model_name="factmonthlysharevalue",
            constraint=models.UniqueConstraint(fields=("month", "instrument", "currency", "row_hash"), name="uq_monthly_values_dedupe"),
        ),
    ]


