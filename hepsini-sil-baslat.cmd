@echo off
rem Cift tikla: BUTUN testleri siler (SIL yazmadan silmez), sonra sunucuyu baslatir.
setlocal
set "TEMIZLE=--hepsi"
call "%~dp0yeniden-baslat.cmd" %*
