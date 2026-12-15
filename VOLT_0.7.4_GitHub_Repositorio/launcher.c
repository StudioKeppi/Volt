typedef unsigned short W;
typedef unsigned long DWORD;
typedef int BOOL;
typedef void *HANDLE;
typedef unsigned char BYTE;
typedef unsigned short WORD;
#define API __declspec(dllimport)
#define WINAPI __stdcall
#define INVALID_HANDLE_VALUE ((HANDLE)(long long)-1)
typedef struct { DWORD cb; W *lpReserved,*lpDesktop,*lpTitle; DWORD dwX,dwY,dwXSize,dwYSize,dwXCountChars,dwYCountChars,dwFillAttribute,dwFlags; WORD wShowWindow,cbReserved2; BYTE *lpReserved2; HANDLE hStdInput,hStdOutput,hStdError; } STARTUPINFO;
typedef struct { HANDLE hProcess,hThread; DWORD dwProcessId,dwThreadId; } PROCESS_INFORMATION;
API DWORD WINAPI GetTempPathW(DWORD,W*);
API unsigned int WINAPI GetTempFileNameW(const W*,const W*,unsigned int,W*);
API BOOL WINAPI DeleteFileW(const W*);
API BOOL WINAPI CreateDirectoryW(const W*,void*);
API BOOL WINAPI RemoveDirectoryW(const W*);
API HANDLE WINAPI CreateFileW(const W*,DWORD,DWORD,void*,DWORD,DWORD,HANDLE);
API BOOL WINAPI WriteFile(HANDLE,const void*,DWORD,DWORD*,void*);
API BOOL WINAPI CloseHandle(HANDLE);
API DWORD WINAPI GetSystemDirectoryW(W*,DWORD);
API BOOL WINAPI CreateProcessW(const W*,W*,void*,void*,BOOL,DWORD,void*,const W*,STARTUPINFO*,PROCESS_INFORMATION*);
API DWORD WINAPI WaitForSingleObject(HANDLE,DWORD);
API BOOL WINAPI GetExitCodeProcess(HANDLE,DWORD*);
API void WINAPI ExitProcess(unsigned int);
API int WINAPI MessageBoxW(void*,const W*,const W*,unsigned int);
#include "payload.h"
static W temp[1024], folder[1024], path[1024], exe[1024], cmd[4096], item[1024];
static STARTUPINFO si; static PROCESS_INFORMATION pi;
static void append(W *dest,const W *src){while(*dest)++dest;while((*dest++=*src++)){} }
static void join(W *dest,const W* a,const W*b){*dest=0;append(dest,a);append(dest,b);}
static void fail(const W* message){MessageBoxW(0,message,L"KEPPI VOLT | Instalacao",0x10);ExitProcess(1);}
void entry(void){
 DWORD n=GetTempPathW(1024,temp),written=0,result=1;
 if(!n||n>=900||!GetTempFileNameW(temp,L"KVT",0,folder))fail(L"Nao foi possivel preparar a pasta temporaria.");
 if(!DeleteFileW(folder)||!CreateDirectoryW(folder,0))fail(L"Nao foi possivel criar a pasta de instalacao.");
 join(path,folder,L"\\setup.ps1");
 HANDLE f=CreateFileW(path,0x40000000,0,0,2,0x80,0);
 if(f==INVALID_HANDLE_VALUE)fail(L"Nao foi possivel preparar o instalador.");
 BOOL ok=WriteFile(f,payload,(DWORD)sizeof(payload),&written,0);CloseHandle(f);
 if(!ok||written!=sizeof(payload))fail(L"Nao foi possivel escrever o instalador.");
 n=GetSystemDirectoryW(exe,1024);if(!n||n>=900)fail(L"Windows PowerShell nao encontrado.");
 append(exe,L"\\WindowsPowerShell\\v1.0\\powershell.exe");
 append(cmd,L"\"");append(cmd,exe);append(cmd,L"\" -NoProfile -STA -ExecutionPolicy RemoteSigned -File \"");append(cmd,path);append(cmd,L"\"");
 si.cb=sizeof(si);si.dwFlags=0;si.wShowWindow=1;
 if(!CreateProcessW(exe,cmd,0,0,0,0x08000000,0,folder,&si,&pi))fail(L"Nao foi possivel abrir o instalador grafico.");
 CloseHandle(pi.hThread);WaitForSingleObject(pi.hProcess,0xffffffff);GetExitCodeProcess(pi.hProcess,&result);CloseHandle(pi.hProcess);
 const W *files[]={L"\\setup.ps1",L"\\status.txt",L"\\child-out.txt",L"\\child-err.txt",L"\\halo.zip",L"\\python-3.14.11-amd64.exe"};
 for(unsigned i=0;i<sizeof(files)/sizeof(files[0]);i++){join(item,folder,files[i]);DeleteFileW(item);}RemoveDirectoryW(folder);
 if(result)MessageBoxW(0,L"O instalador grafico encontrou um erro. Consulte %LOCALAPPDATA%\\KeppiVoltLogs.",L"KEPPI VOLT",0x30);
 ExitProcess(result);
}
