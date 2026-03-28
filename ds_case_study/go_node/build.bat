@echo off
echo ============================================================
echo   Building Blockchain Node (Go)...
echo ============================================================
go build -o blockchain_node.exe .
if %errorlevel% neq 0 (
    echo BUILD FAILED!
    pause
    exit /b 1
)
echo.
echo  blockchain_node.exe built successfully!
echo  Binary size:
dir blockchain_node.exe | findstr blockchain_node.exe
echo.
echo  To run (4 terminals on this machine):
echo    blockchain_node.exe -local 1
echo    blockchain_node.exe -local 2
echo    blockchain_node.exe -local 3
echo    blockchain_node.exe -local 4
echo.
echo  To run on 4 laptops (edit config.go IPs first):
echo    blockchain_node.exe 1   (Snigdha's laptop)
echo    blockchain_node.exe 2   (Suhitha's laptop)
echo    blockchain_node.exe 3   (Shivani's laptop)
echo    blockchain_node.exe 4   (Druthi's laptop)
echo.
pause
