"""
Test script to validate SAP B1 and Telegram configuration
Run this before starting the main service
"""

import sys
from config import Config
from sap_client import SAPB1Client
from telegram_notifier import TelegramNotifier


def test_sap_connection():
    """Test SAP B1 connection"""
    print("=" * 60)
    print("Testing SAP B1 Connection...")
    print("=" * 60)

    client = SAPB1Client()

    print(f"SAP URL: {Config.SAP_BASE_URL}")
    print(f"Company DB: {Config.SAP_COMPANY_DB}")
    print(f"Username: {Config.SAP_USERNAME}")
    print()

    if client.login():
        print("✓ Successfully connected to SAP B1")
        print(f"  Session ID: {client.session_id}")

        # Try to get pending invoices
        print("\nTesting invoice query...")
        invoices = client.get_pending_invoices()
        print(f"  Found {len(invoices)} pending invoices")

        if invoices:
            print("\n  Sample invoice:")
            print(f"    DocEntry: {invoices[0].get('DocEntry')}")
            print(f"    DocNum: {invoices[0].get('DocNum')}")

        client.logout()
        print("\n✓ SAP B1 test passed")
        return True
    else:
        print("✗ Failed to connect to SAP B1")
        print("\nPlease check:")
        print("  - SAP credentials in .env file")
        print("  - Network connectivity to SAP server")
        print("  - SAP Service Layer is running")
        return False


def test_telegram():
    """Test Telegram bot configuration"""
    print("\n" + "=" * 60)
    print("Testing Telegram Bot...")
    print("=" * 60)

    if not Config.TELEGRAM_BOT_TOKEN or not Config.TELEGRAM_CHAT_ID:
        print("⚠ Telegram not configured (optional)")
        print("  Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env to enable")
        return True

    print(f"Bot Token: {Config.TELEGRAM_BOT_TOKEN[:20]}...")
    print(f"Chat ID: {Config.TELEGRAM_CHAT_ID}")
    print()

    notifier = TelegramNotifier()

    try:
        print("Sending test message...")
        notifier.send_message("🧪 Test message from SAP-Mdokon Integration Service")
        print("✓ Telegram test passed")
        print("  Check your Telegram group for the test message")
        return True
    except Exception as e:
        print(f"✗ Telegram test failed: {str(e)}")
        print("\nPlease check:")
        print("  - Bot token is correct")
        print("  - Bot is added to the group")
        print("  - Chat ID is correct")
        return False


def test_mdokon():
    """Test Mdokon configuration"""
    print("\n" + "=" * 60)
    print("Testing Mdokon Configuration...")
    print("=" * 60)

    print(f"Mdokon URL: {Config.MDOKON_API_URL}")
    print(f"API Key: {Config.MDOKON_API_KEY}")
    print("\n⚠ Note: Mdokon connection will be tested during actual integration")
    print("  (Cannot test without real invoice data)")
    return True


def main():
    """Run all tests"""
    print("\n" + "=" * 60)
    print("SAP B1 to Mdokon Integration - Connection Test")
    print("=" * 60)
    print()

    results = []

    # Test SAP connection
    results.append(("SAP B1", test_sap_connection()))

    # Test Telegram
    results.append(("Telegram", test_telegram()))

    # Test Mdokon config
    results.append(("Mdokon", test_mdokon()))

    # Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)

    all_passed = True
    for name, passed in results:
        status = "✓ PASS" if passed else "✗ FAIL"
        print(f"{status}: {name}")
        if not passed:
            all_passed = False

    print("=" * 60)

    if all_passed:
        print("\n✓ All tests passed! You can now run the main service.")
        print("  Run: python main.py")
        return 0
    else:
        print("\n✗ Some tests failed. Please fix the issues before running the service.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
