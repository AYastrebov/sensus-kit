/* SPDX-License-Identifier: MIT
 * A call into the unit's own libraries that nobody has tried on this unit may end the app. It must not do so at every start. */
#include "../car.h"

static void mark(wchar_t *path, const wchar_t *name) { wsprintfW(path, L"%sdata\\%s", tile_base(), name); }
int may_ask(const wchar_t *name)
{
  wchar_t path[320], was[24] = { 0 };
  DWORD n = 0;
  mark(path, name);
  HANDLE f = CreateFileW(path, GENERIC_READ, 0, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
  if (f != INVALID_HANDLE_VALUE) {
    if (!ReadFile(f, was, sizeof was - 2, &n, 0)) n = 0;
    CloseHandle(f);
    const wchar_t *v = tile_version();
    int i = 0;
    while (v[i] && was[i] == v[i]) i++;
    if (!v[i]) { ihu_log(L"[host] the app ended while it was %s: it does not ask any more", name); return 0; }
  }
  f = CreateFileW(path, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
  if (f != INVALID_HANDLE_VALUE) { WriteFile(f, tile_version(), (DWORD)ihu_wcslen(tile_version()) * 2, &n, 0); FlushFileBuffers(f); CloseHandle(f); }
  return 1;
}
void asked_well(const wchar_t *name) { wchar_t path[320]; mark(path, name); DeleteFileW(path); }
