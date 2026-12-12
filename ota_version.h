// Version ordering for the OTA downgrade check. Plain C++ so tests can build it
// on the host (tests/test_firmware_ota_source.py).
#pragma once

#include <stdio.h>
#include <string.h>

// "X.Y.Z" or "X.Y.Z-prerelease".
inline bool validVersion(const char* v) {
  unsigned major, minor, patch;
  int end = 0;
  if (strspn(v, "0123456789.-abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ") != strlen(v)) {
    return false;
  }
  if (sscanf(v, "%u.%u.%u%n", &major, &minor, &patch, &end) != 3) {
    return false;
  }
  return v[end] == '\0' || (v[end] == '-' && v[end + 1] != '\0');
}

// Both arguments must be valid. Prereleases compare as text, which orders our
// "0.dev.<date>" builds correctly.
inline int compareVersion(const char* a, const char* b) {
  unsigned x[3] = {0, 0, 0}, y[3] = {0, 0, 0};
  sscanf(a, "%u.%u.%u", &x[0], &x[1], &x[2]);
  sscanf(b, "%u.%u.%u", &y[0], &y[1], &y[2]);
  for (int i = 0; i < 3; i++) {
    if (x[i] != y[i]) {
      return x[i] > y[i] ? 1 : -1;
    }
  }
  const char* p = strchr(a, '-');
  const char* q = strchr(b, '-');
  if (!p || !q) {
    return (p ? -1 : 0) + (q ? 1 : 0);  // a release outranks its prereleases
  }
  int order = strcmp(p, q);
  return (order > 0) - (order < 0);
}
