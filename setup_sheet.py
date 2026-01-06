import asyncio
from app.services.sheets import sheets_service

async def main():
    print("Setting up Google Sheet...")
    await sheets_service.setup_spreadsheet()
    print("Done.")

if __name__ == "__main__":
    asyncio.run(main())
