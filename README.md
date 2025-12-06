# SAP B1 to Mdokon Integration Service

A Python application that automatically integrates Purchase Invoices (A/P Invoices) from SAP Business One to Mdokon system.

## Features

- Automatic synchronization every 2 minutes
- Handles pagination for large datasets
- Combines duplicate line items intelligently
- Error tracking and automatic retry mechanism
- Telegram notifications for all operations
- Comprehensive logging

## Project Structure

```
Prixod/
├── main.py                    # Main entry point and scheduler
├── integration_service.py     # Core integration logic
├── sap_client.py             # SAP B1 API client
├── mdokon_client.py          # Mdokon API client
├── data_transformer.py       # Data transformation logic
├── error_tracker.py          # Error logging and tracking
├── telegram_notifier.py      # Telegram notifications
├── config.py                 # Configuration management
├── requirements.txt          # Python dependencies
├── .env                      # Environment variables (create this)
├── .env.example             # Example environment file
├── errors.json              # Error log (auto-generated)
└── integration.log          # Application log (auto-generated)
```

## Installation

1. Install Python 3.8 or higher

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Create `.env` file from example:
```bash
cp .env.example .env
```

4. Configure your `.env` file with actual credentials:
```env
# SAP B1 Configuration
SAP_BASE_URL=https://su15-04.sb1.cloud/ServiceLayer/b1s/v2
SAP_COMPANY_DB=KOMETA1
SAP_USERNAME=sb1cloud\\kome_supermarketk
SAP_PASSWORD=M0++PAb3WI9

# Mdokon Configuration
MDOKON_API_URL=https://cabinet.mdokon.uz/services/web/api/documents-in-sap
MDOKON_API_KEY=0f927fec-ac3f-11f0-8695-0242ac130002

# Telegram Configuration
TELEGRAM_BOT_TOKEN=your_telegram_bot_token_here
TELEGRAM_CHAT_ID=your_telegram_chat_id_here

# Application Configuration
CHECK_INTERVAL_MINUTES=2
RETRY_INTERVAL_HOURS=1
ERROR_LOG_FILE=errors.json
```

## Configuration

### Telegram Bot Setup

1. Create a bot using [@BotFather](https://t.me/botfather) on Telegram
2. Get your bot token
3. Add the bot to your group
4. Get the chat ID using [@userinfobot](https://t.me/userinfobot)

### SAP B1 SQL Queries

The application requires two SQL queries to be configured in SAP B1:

#### Query 1: PurchaseDocTitle
```sql
SELECT
    T0."DocEntry",
    T0."CardName",
    T1."U_MDokonId",
    T0."DocTotal"
FROM "OPCH" T0
INNER JOIN "OCRD" T1 ON T0."CardCode" = T1."CardCode"
WHERE T0."DocEntry" = :DocEntry
```

#### Query 2: PurchaseDocLines
```sql
SELECT
    T0."U_ID",
    T0."Dscription",
    T0."ItemCode",
    T0."UomEntry",
    T0."U_price",
    T0."Quantity",
    T0."Price"
FROM "PCH1" T0
WHERE T0."DocEntry" = :DocEntry
```

## Usage

### Start the Service

```bash
python main.py
```

The service will:
- Check for pending invoices every 2 minutes
- Retry failed integrations every 1 hour
- Send Telegram notifications for all operations
- Log all activities to `integration.log`

### Manual Testing

You can test individual components:

```python
from integration_service import IntegrationService

service = IntegrationService()

# Process pending invoices once
service.process_pending_invoices()

# Retry failed integrations once
service.retry_failed_integrations()
```

## How It Works

### 1. Fetch Pending Invoices
- Queries SAP for invoices where `U_Integration = 'No'` and `Cancelled = 'tNO'`
- Handles pagination (20 records per page)

### 2. Get Invoice Details
- Fetches header information (organization, total amount)
- Fetches line items (products, quantities, prices)

### 3. Transform Data
- Combines duplicate items by `ItemCode`
- Calculates weighted average price
- Takes maximum sale price
- Formats data for Mdokon API

### 4. Send to Mdokon
- Posts transformed data to Mdokon API
- Updates SAP integration status on success
- Logs errors for retry on failure

### 5. Error Handling
- Failed integrations saved to `errors.json`
- Automatic retry every hour
- Telegram notifications for all events

## Duplicate Item Handling

When multiple line items have the same `ItemCode`, they are combined:

```
Example:
Row 1: ItemCode=12345, Qty=1, Price=12000, SalePrice=15000
Row 2: ItemCode=12345, Qty=6, Price=10000, SalePrice=16000

Combined:
ItemCode=12345
Quantity=7
Price=(1*12000 + 6*10000) / 7 = 10285.71
SalePrice=16000 (max)
```

## Data Transformation

### SAP to Mdokon Mapping

| Mdokon Field | SAP Source | Notes |
|--------------|-----------|-------|
| apiKey | Config | From .env |
| DocEntry | DocEntry | Direct mapping |
| organizationName | CardName | From header |
| sapOrganizationId | U_MDokonId | From header |
| totalAmount | DocTotal | From header |
| sapProductId | U_ID | From line items |
| productName | Dscription | From line items |
| productBarcode | ItemCode | From line items |
| productUomId | UomEntry | 1 if UomEntry=8, else 2 |
| salePrice | U_price | Max value for duplicates |
| quantity | Quantity | Sum for duplicates |
| price | Price | Weighted average |

## Monitoring

### Logs

Check `integration.log` for detailed operation logs:
```bash
tail -f integration.log
```

### Error Tracking

Check `errors.json` for failed integrations:
```bash
cat errors.json
```

### Telegram Notifications

The bot sends notifications for:
- Integration errors
- Integration successes
- Retry results
- Batch summaries

## Troubleshooting

### Common Issues

1. **SSL Certificate Errors**
   - The application disables SSL verification for SAP B1
   - Warnings are suppressed automatically

2. **Authentication Failed**
   - Check SAP credentials in `.env`
   - Ensure username format: `domain\\username`

3. **Telegram Not Working**
   - Verify bot token and chat ID
   - Ensure bot is added to the group

4. **No Invoices Found**
   - Check `U_Integration` field exists in SAP
   - Verify filter criteria

### Debug Mode

Enable detailed logging:
```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

## Production Deployment

### Windows Service

Use `NSSM` (Non-Sucking Service Manager):
```bash
nssm install SAPMdokonIntegration "C:\Python\python.exe" "C:\path\to\main.py"
nssm start SAPMdokonIntegration
```

### Linux Service

Create systemd service:
```bash
sudo nano /etc/systemd/system/sap-mdokon.service
```

```ini
[Unit]
Description=SAP B1 to Mdokon Integration
After=network.target

[Service]
Type=simple
User=your_user
WorkingDirectory=/path/to/Prixod
ExecStart=/usr/bin/python3 /path/to/Prixod/main.py
Restart=always

[Install]
WantedBy=multi-user.target
```

Enable and start:
```bash
sudo systemctl enable sap-mdokon
sudo systemctl start sap-mdokon
```

## Security Considerations

1. Keep `.env` file secure and never commit it
2. Use strong passwords
3. Limit SAP user permissions to only required operations
4. Keep Telegram bot token private

## License

Proprietary - Internal Use Only

## Support

For issues or questions, contact the development team.
