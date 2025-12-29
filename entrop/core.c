
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT __attribute__((visibility("default")))
#endif

typedef enum {
    TOK_NUMBER,
    TOK_VAR_X,
    TOK_VAR_Y,
    TOK_PARAM_A,
    TOK_PARAM_B,
    TOK_PARAM_C,
    TOK_PARAM_D,
    TOK_OP_ADD,
    TOK_OP_SUB,
    TOK_OP_MUL,
    TOK_OP_DIV,
    TOK_OP_POW
} TokenType;

typedef struct {
    TokenType type;
    double value;
} Token;

typedef struct {
    Token *rpn;
    int count;
} Expr;

static int is_space_ch(char c) {
    return c==' ' || c=='\t' || c=='\n' || c=='\r';
}

static int is_digit_ch(char c) {
    return (c>='0' && c<='9') || c=='.';
}

static int precedence(TokenType t) {
    switch (t) {
        case TOK_OP_ADD:
        case TOK_OP_SUB: return 1;
        case TOK_OP_MUL:
        case TOK_OP_DIV: return 2;
        case TOK_OP_POW: return 3;
        default: return 0;
    }
}

static int is_right_assoc(TokenType t) {
    return t == TOK_OP_POW;
}

static int parse_expression(const char *text, Expr *out_expr) {
    int cap = 128;
    Token *output = (Token*)malloc(sizeof(Token)*cap);
    int out_count = 0;

    TokenType op_stack[256];
    int op_top = 0;

    int i = 0;
    int expect_unary = 1;

    while (text[i] != '\0') {
        char c = text[i];
        if (is_space_ch(c)) { i++; continue; }

        if (is_digit_ch(c)) {
            char *endptr;
            double v = strtod(&text[i], &endptr);
            i = (int)(endptr - text);
            if (out_count >= cap) {
                cap *= 2;
                output = (Token*)realloc(output, sizeof(Token)*cap);
            }
            output[out_count].type = TOK_NUMBER;
            output[out_count].value = v;
            out_count++;
            expect_unary = 0;
            continue;
        }

        if ((c>='a' && c<='z') || (c>='A' && c<='Z')) {
            TokenType ttype;
            if (c=='x' || c=='X') ttype = TOK_VAR_X;
            else if (c=='y' || c=='Y') ttype = TOK_VAR_Y;
            else if (c=='a' || c=='A') ttype = TOK_PARAM_A;
            else if (c=='b' || c=='B') ttype = TOK_PARAM_B;
            else if (c=='c' || c=='C') ttype = TOK_PARAM_C;
            else if (c=='d' || c=='D') ttype = TOK_PARAM_D;
            else { free(output); return -1; }
            if (out_count >= cap) {
                cap *= 2;
                output = (Token*)realloc(output, sizeof(Token)*cap);
            }
            output[out_count].type = ttype;
            output[out_count].value = 0.0;
            out_count++;
            i++;
            expect_unary = 0;
            continue;
        }

        if (c=='+' || c=='-' || c=='*' || c=='/' || c=='^') {
            TokenType optype;
            if (c=='+') optype = TOK_OP_ADD;
            else if (c=='-') {
                if (expect_unary) {
                    if (out_count >= cap) {
                        cap *= 2;
                        output = (Token*)realloc(output, sizeof(Token)*cap);
                    }
                    output[out_count].type = TOK_NUMBER;
                    output[out_count].value = 0.0;
                    out_count++;
                    optype = TOK_OP_SUB;
                } else optype = TOK_OP_SUB;
            } else if (c=='*') optype = TOK_OP_MUL;
            else if (c=='/') optype = TOK_OP_DIV;
            else optype = TOK_OP_POW;

            while (op_top > 0) {
                TokenType top = op_stack[op_top-1];
                if (top==TOK_OP_ADD || top==TOK_OP_SUB ||
                    top==TOK_OP_MUL || top==TOK_OP_DIV ||
                    top==TOK_OP_POW) {
                    int p1 = precedence(top);
                    int p2 = precedence(optype);
                    if (p1>p2 || (p1==p2 && !is_right_assoc(optype))) {
                        if (out_count >= cap) {
                            cap *= 2;
                            output = (Token*)realloc(output, sizeof(Token)*cap);
                        }
                        output[out_count].type = top;
                        output[out_count].value = 0.0;
                        out_count++;
                        op_top--;
                        continue;
                    }
                }
                break;
            }
            op_stack[op_top++] = optype;
            i++;
            expect_unary = 1;
            continue;
        }

        if (c=='(') {
            op_stack[op_top++] = (TokenType)(-1);
            i++;
            expect_unary = 1;
            continue;
        }

        if (c==')') {
            int found = 0;
            while (op_top > 0) {
                TokenType ttype = op_stack[--op_top];
                if ((int)ttype == -1) { found = 1; break; }
                if (out_count >= cap) {
                    cap *= 2;
                    output = (Token*)realloc(output, sizeof(Token)*cap);
                }
                output[out_count].type = ttype;
                output[out_count].value = 0.0;
                out_count++;
            }
            if (!found) { free(output); return -1; }
            i++;
            expect_unary = 0;
            continue;
        }

        free(output);
        return -1;
    }

    while (op_top > 0) {
        TokenType ttype = op_stack[--op_top];
        if ((int)ttype == -1) { free(output); return -1; }
        if (out_count >= cap) {
            cap *= 2;
            output = (Token*)realloc(output, sizeof(Token)*cap);
        }
        output[out_count].type = ttype;
        output[out_count].value = 0.0;
        out_count++;
    }

    out_expr->rpn = output;
    out_expr->count = out_count;
    return 0;
}

static double eval_expr(const Expr *expr, double x, double y, const double *params) {
    double stack[256];
    int sp = 0;
    for (int i=0; i<expr->count; ++i) {
        Token t = expr->rpn[i];
        switch (t.type) {
            case TOK_NUMBER: stack[sp++] = t.value; break;
            case TOK_VAR_X:  stack[sp++] = x; break;
            case TOK_VAR_Y:  stack[sp++] = y; break;
            case TOK_PARAM_A: stack[sp++] = params?params[0]:0.0; break;
            case TOK_PARAM_B: stack[sp++] = params?params[1]:0.0; break;
            case TOK_PARAM_C: stack[sp++] = params?params[2]:0.0; break;
            case TOK_PARAM_D: stack[sp++] = params?params[3]:0.0; break;
            case TOK_OP_ADD: {
                double b = stack[--sp]; double a = stack[--sp];
                stack[sp++] = a+b; break;
            }
            case TOK_OP_SUB: {
                double b = stack[--sp]; double a = stack[--sp];
                stack[sp++] = a-b; break;
            }
            case TOK_OP_MUL: {
                double b = stack[--sp]; double a = stack[--sp];
                stack[sp++] = a*b; break;
            }
            case TOK_OP_DIV: {
                double b = stack[--sp]; double a = stack[--sp];
                if (fabs(b)<1e-14) stack[sp++] = 0.0;
                else stack[sp++] = a/b; break;
            }
            case TOK_OP_POW: {
                double b = stack[--sp]; double a = stack[--sp];
                stack[sp++] = pow(a,b); break;
            }
            default: break;
        }
    }
    return sp>0 ? stack[sp-1] : 0.0;
}

/* Graph structure */
typedef struct {
    int n;
    int *row_ptr;
    int *col_ind;
} CSRGraph;

/* Tarjan SCC */
static void tarjan_visit(int v,
                         CSRGraph *g,
                         int *index,
                         int *lowlink,
                         int *onstack,
                         int *stack,
                         int *stack_top,
                         int *current_index,
                         int *self_loop,
                         int *comp_id,
                         int *comp_count,
                         int *is_recurrent) {
    index[v] = *current_index;
    lowlink[v] = *current_index;
    (*current_index)++;
    stack[(*stack_top)++] = v;
    onstack[v] = 1;

    for (int k=g->row_ptr[v]; k<g->row_ptr[v+1]; ++k) {
        int w = g->col_ind[k];
        if (index[w] == -1) {
            tarjan_visit(w, g, index, lowlink, onstack, stack,
                         stack_top, current_index, self_loop,
                         comp_id, comp_count, is_recurrent);
            if (lowlink[w] < lowlink[v]) lowlink[v] = lowlink[w];
        } else if (onstack[w]) {
            if (index[w] < lowlink[v]) lowlink[v] = index[w];
        }
    }

    if (lowlink[v] == index[v]) {
        int w;
        int size = 0;
        int has_self = 0;
        do {
            w = stack[--(*stack_top)];
            onstack[w] = 0;
            comp_id[w] = *comp_count;
            size++;
            if (self_loop[w]) has_self = 1;
        } while (w != v);

        if (size>1 || has_self) {
            for (int i=0; i<g->n; ++i)
                if (comp_id[i]==*comp_count) is_recurrent[i] = 1;
        }
        (*comp_count)++;
    }
}

static void tarjan_scc(CSRGraph *g, int *self_loop, int *is_recurrent) {
    int n = g->n;
    int *index = (int*)malloc(sizeof(int)*n);
    int *lowlink = (int*)malloc(sizeof(int)*n);
    int *stack = (int*)malloc(sizeof(int)*n);
    int *onstack = (int*)malloc(sizeof(int)*n);
    int *comp_id = (int*)malloc(sizeof(int)*n);

    for (int i=0;i<n;++i){
        index[i]=-1; lowlink[i]=0; onstack[i]=0; comp_id[i]=-1; is_recurrent[i]=0;
    }
    int stack_top=0, current_index=0, comp_count=0;

    for (int i=0;i<n;++i)
        if (index[i]==-1)
            tarjan_visit(i,g,index,lowlink,onstack,stack,&stack_top,&current_index,
                         self_loop,comp_id,&comp_count,is_recurrent);

    free(index); free(lowlink); free(stack); free(onstack); free(comp_id);
}

/* Power iteration and stationary distribution */
static void power_iteration_pf(int n,
                               int *row_ptr, int *col_ind,
                               int max_iter, double tol,
                               double *out_lambda,
                               double *out_eigen) {
    double *x = (double*)malloc(sizeof(double)*n);
    double *y = (double*)malloc(sizeof(double)*n);
    for (int i=0;i<n;++i) x[i]=1.0;
    double lambda = 0.0;

    for (int it=0; it<max_iter; ++it) {
        for (int i=0;i<n;++i) {
            double s=0.0;
            for (int k=row_ptr[i]; k<row_ptr[i+1]; ++k) {
                int j = col_ind[k];
                s += x[j];
            }
            y[i]=s;
        }
        double num=0.0, den=0.0;
        for (int i=0;i<n;++i){ num+=x[i]*y[i]; den+=x[i]*x[i]; }
        lambda = (den>0.0)? num/den : 0.0;
        double norm=0.0;
        for (int i=0;i<n;++i) norm+=y[i]*y[i];
        norm = sqrt(norm);
        if (norm==0.0) break;
        for (int i=0;i<n;++i) y[i]/=norm;

        double diff_vec=0.0;
        for (int i=0;i<n;++i){
            double d=fabs(y[i]-x[i]);
            if (d>diff_vec) diff_vec=d;
            x[i]=y[i];
        }
        if (diff_vec<tol) break;
    }
    for (int i=0;i<n;++i) out_eigen[i]=x[i];
    *out_lambda = lambda;
    free(x); free(y);
}

static void stationary_distribution(int n,
                                    int *row_ptr, int *col_ind,
                                    const double *eigen,
                                    double lambda,
                                    int max_iter, double tol,
                                    double *out_m) {
    double *x = (double*)malloc(sizeof(double)*n);
    double *y = (double*)malloc(sizeof(double)*n);
    for (int i=0;i<n;++i) x[i]=1.0/(double)n;

    for (int it=0; it<max_iter; ++it) {
        for (int i=0;i<n;++i) y[i]=0.0;
        for (int i=0;i<n;++i){
            double ei = eigen[i];
            if (ei<=0.0) continue;
            if (row_ptr[i]==row_ptr[i+1]) continue;
            for (int k=row_ptr[i]; k<row_ptr[i+1]; ++k){
                int j = col_ind[k];
                double ej = eigen[j];
                double pij = (lambda>0.0)? ej/(lambda*ei) : 0.0;
                y[j] += pij*x[i];
            }
        }
        double sum=0.0;
        for (int i=0;i<n;++i) sum+=y[i];
        if (sum==0.0) break;
        for (int i=0;i<n;++i) y[i]/=sum;

        double diff=0.0;
        for (int i=0;i<n;++i){
            double d=fabs(y[i]-x[i]);
            if (d>diff) diff=d;
            x[i]=y[i];
        }
        if (diff<tol) break;
    }
    for (int i=0;i<n;++i) out_m[i]=x[i];
    free(x); free(y);
}

/* Main exported function
   Added parameter samples_per_cell to control sampling density.
*/
EXPORT void compute_max_entropy(
    const char *expr1_str,
    const char *expr2_str,
    const double *params,
    int num_params,
    double xmin,
    double xmax,
    double ymin,
    double ymax,
    int nx,
    int ny,
    int samples_per_cell,
    int max_iter,
    double tol,
    double *out_measures,
    int *out_recurrent_count,
    double *out_lambda_max
) {
    (void)num_params;

    int N = nx*ny;
    if (out_lambda_max) *out_lambda_max = 0.0;
    if (N<=0){
        if (out_recurrent_count) *out_recurrent_count = 0;
        return;
    }
    for (int i=0;i<N;++i) out_measures[i]=0.0;

    Expr ex, ey;
    if (parse_expression(expr1_str,&ex)!=0){
        if (out_recurrent_count) *out_recurrent_count = 0;
        return;
    }
    if (parse_expression(expr2_str,&ey)!=0){
        free(ex.rpn);
        if (out_recurrent_count) *out_recurrent_count = 0;
        return;
    }

    double dx = (xmax-xmin)/(double)nx;
    double dy = (ymax-ymin)/(double)ny;

    if (samples_per_cell<=0) samples_per_cell = 1;
    int side = (int)(sqrt((double)samples_per_cell)+0.5);
    if (side<1) side=1;
    int S = side*side;

    int cap_edges = N * 4;
    if (cap_edges<1024) cap_edges=1024;
    int *src = (int*)malloc(sizeof(int)*cap_edges);
    int *dst = (int*)malloc(sizeof(int)*cap_edges);
    int edge_count=0;

    for (int iy=0; iy<ny; ++iy){
        for (int ix=0; ix<nx; ++ix){
            int cell = iy*nx + ix;
            int local[128];
            int local_count=0;

            for (int sy=0; sy<side; ++sy){
                for (int sx=0; sx<side; ++sx){
                    double ox = ((double)sx + 0.5)/ (double)side;
                    double oy = ((double)sy + 0.5)/ (double)side;

                    double x = xmin + ((double)ix + ox)*dx;
                    double y = ymin + ((double)iy + oy)*dy;

                    double u = eval_expr(&ex,x,y,params);
                    double v = eval_expr(&ey,x,y,params);

                    if (u<xmin || u>xmax || v<ymin || v>ymax) continue;

                    int jx = (int)((u-xmin)/dx);
                    int jy = (int)((v-ymin)/dy);
                    if (jx<0) jx=0; if (jx>=nx) jx=nx-1;
                    if (jy<0) jy=0; if (jy>=ny) jy=ny-1;

                    int to = jy*nx + jx;
                    int exists=0;
                    for (int t=0; t<local_count; ++t){
                        if (local[t]==to){exists=1; break;}
                    }
                    if (!exists && local_count<128){
                        local[local_count++] = to;
                    }
                }
            }

            for (int t=0; t<local_count; ++t){
                if (edge_count>=cap_edges){
                    cap_edges*=2;
                    src = (int*)realloc(src,sizeof(int)*cap_edges);
                    dst = (int*)realloc(dst,sizeof(int)*cap_edges);
                }
                src[edge_count]=cell;
                dst[edge_count]=local[t];
                edge_count++;
            }
        }
    }

    int *row_ptr = (int*)malloc(sizeof(int)*(N+1));
    int *col_ind = (int*)malloc(sizeof(int)*edge_count);
    for (int i=0;i<=N;++i) row_ptr[i]=0;
    for (int e=0;e<edge_count;++e){
        int s = src[e];
        if (s>=0 && s<N) row_ptr[s+1]++;
    }
    for (int i=0;i<N;++i) row_ptr[i+1]+=row_ptr[i];
    int *cursor = (int*)malloc(sizeof(int)*N);
    for (int i=0;i<N;++i) cursor[i]=row_ptr[i];

    int *self_loop = (int*)malloc(sizeof(int)*N);
    for (int i=0;i<N;++i) self_loop[i]=0;

    for (int e=0;e<edge_count;++e){
        int s=src[e]; int d=dst[e];
        if (s==d) self_loop[s]=1;
        int idx = cursor[s]++;
        col_ind[idx]=d;
    }
    free(cursor);
    free(src); free(dst);

    CSRGraph g; g.n=N; g.row_ptr=row_ptr; g.col_ind=col_ind;
    int *is_recurrent = (int*)malloc(sizeof(int)*N);
    tarjan_scc(&g,self_loop,is_recurrent);

    int *reindex = (int*)malloc(sizeof(int)*N);
    int recurrent_count=0;
    for (int i=0;i<N;++i){
        if (is_recurrent[i]) reindex[i]=recurrent_count++;
        else reindex[i]=-1;
    }
    if (out_recurrent_count) *out_recurrent_count = recurrent_count;

    if (recurrent_count==0){
        free(ex.rpn); free(ey.rpn);
        free(row_ptr); free(col_ind);
        free(self_loop); free(is_recurrent); free(reindex);
        return;
    }

    int *orig_index = (int*)malloc(sizeof(int)*recurrent_count);
    for (int i=0;i<N;++i){
        int r = reindex[i];
        if (r>=0) orig_index[r]=i;
    }

    int *row_ptr_r = (int*)malloc(sizeof(int)*(recurrent_count+1));
    for (int i=0;i<=recurrent_count;++i) row_ptr_r[i]=0;
    int edges_r=0;
    for (int i=0;i<N;++i){
        if (!is_recurrent[i]) continue;
        int r = reindex[i];
        for (int k=row_ptr[i]; k<row_ptr[i+1]; ++k){
            int j = col_ind[k];
            if (!is_recurrent[j]) continue;
            row_ptr_r[r+1]++;
            edges_r++;
        }
    }
    for (int i=0;i<recurrent_count;++i) row_ptr_r[i+1]+=row_ptr_r[i];
    int *col_ind_r = (int*)malloc(sizeof(int)*edges_r);
    int *cursor_r = (int*)malloc(sizeof(int)*recurrent_count);
    for (int i=0;i<recurrent_count;++i) cursor_r[i]=row_ptr_r[i];
    for (int i=0;i<N;++i){
        if (!is_recurrent[i]) continue;
        int r = reindex[i];
        for (int k=row_ptr[i]; k<row_ptr[i+1]; ++k){
            int j = col_ind[k];
            if (!is_recurrent[j]) continue;
            int rj = reindex[j];
            int idx = cursor_r[r]++;
            col_ind_r[idx]=rj;
        }
    }
    free(cursor_r);

    double *eigen = (double*)malloc(sizeof(double)*recurrent_count);
    double lambda_max=0.0;
    power_iteration_pf(recurrent_count,row_ptr_r,col_ind_r,max_iter,tol,
                       &lambda_max,eigen);
    double *m = (double*)malloc(sizeof(double)*recurrent_count);
    stationary_distribution(recurrent_count,row_ptr_r,col_ind_r,
                            eigen,lambda_max,max_iter,tol,m);
    if (out_lambda_max) *out_lambda_max = lambda_max;

    for (int i=0;i<N;++i) out_measures[i]=0.0;
    for (int i=0;i<recurrent_count;++i){
        int idx = orig_index[i];
        if (idx>=0 && idx<N) out_measures[idx]=m[i];
    }

    free(ex.rpn); free(ey.rpn);
    free(row_ptr); free(col_ind);
    free(self_loop); free(is_recurrent); free(reindex); free(orig_index);
    free(row_ptr_r); free(col_ind_r); free(eigen); free(m);
}
