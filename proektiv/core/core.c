
// core.c - batch projective map for A*: P^2 -> P^2 (3D fast path)
#include <math.h>
#ifdef _WIN32
  #define API __declspec(dllexport)
#else
  #define API
#endif
API void map_points(const double* A, const int* charts, const double* u, const double* v,
                    int n, int* out_charts, double* out_u, double* out_v) {
    for (int k = 0; k < n; ++k) {
        int c = charts[k];
        double x,y,z;
        if (c == 0) { x = 1.0; y = u[k]; z = v[k]; }
        else if (c == 1) { x = u[k]; y = 1.0; z = v[k]; }
        else { x = u[k]; y = v[k]; z = 1.0; }
        double X = A[0]*x + A[1]*y + A[2]*z;
        double Y = A[3]*x + A[4]*y + A[5]*z;
        double Z = A[6]*x + A[7]*y + A[8]*z;
        double ax = fabs(X), ay = fabs(Y), az = fabs(Z);
        int oc; double denom, ou, ov;
        if (ax >= ay && ax >= az) { oc = 0; denom = X; ou = Y/denom; ov = Z/denom; }
        else if (ay >= ax && ay >= az) { oc = 1; denom = Y; ou = X/denom; ov = Z/denom; }
        else { oc = 2; denom = Z; ou = X/denom; ov = Y/denom; }
        if (denom == 0.0) { oc = c; ou = 0.0; ov = 0.0; }
        if (ou > 1.0) ou = 1.0; if (ou < -1.0) ou = -1.0;
        if (ov > 1.0) ov = 1.0; if (ov < -1.0) ov = -1.0;
        out_charts[k] = oc; out_u[k] = ou; out_v[k] = ov;
    }
}
