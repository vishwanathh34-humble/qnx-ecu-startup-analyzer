#ifndef ECU_DIAG_ROUTES_H
#define ECU_DIAG_ROUTES_H

#include <stdint.h>

/*
 * Diagnostic routing stress workload. The two modes differ only in how a
 * diagnostic identifier is resolved. Both validate every expected binding.
 */
int validate_diag_routes(int indexed, uint32_t *digest);

#endif
