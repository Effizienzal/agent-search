// Transparent personal usage logger shim for agent-search / ags.
// Streams stdout/stderr verbatim, preserves exit code, and appends 1 JSONL record
// to ~/.local/share/agent-search/usage.jsonl (O_APPEND, atomic for small writes).
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#ifndef REAL_AGS_BIN
#error "Define REAL_AGS_BIN at compile time: cc -O2 -Wall -Wextra -DREAL_AGS_BIN=\"<abs-path-to-agent-search>\" tools/ags_logger_shim.c -o ~/.local/bin/agent-search"
#endif

static uint64_t monotonic_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}

static void write_all(int fd, const char *buf, size_t n) {
    size_t off = 0;
    while (off < n) {
        ssize_t w = write(fd, buf + off, n - off);
        if (w < 0) {
            if (errno == EINTR) continue;
            break;
        }
        off += (size_t)w;
    }
}

static void json_escape_append(FILE *f, const char *s) {
    fputc('"', f);
    for (const unsigned char *p = (const unsigned char *)s; *p; ++p) {
        switch (*p) {
            case '"': fputs("\\\"", f); break;
            case '\\': fputs("\\\\", f); break;
            case '\n': fputs("\\n", f); break;
            case '\r': fputs("\\r", f); break;
            case '\t': fputs("\\t", f); break;
            default:
                if (*p < 0x20) fprintf(f, "\\u%04x", *p);
                else fputc(*p, f);
        }
    }
    fputc('"', f);
}

static void mkdir_p_log_dir(char *path_out, size_t cap) {
    const char *home = getenv("HOME");
    if (!home || !*home) {
        path_out[0] = '\0';
        return;
    }
    char d1[PATH_MAX], d2[PATH_MAX], d3[PATH_MAX];
    snprintf(d1, sizeof(d1), "%s/.local", home);
    snprintf(d2, sizeof(d2), "%s/.local/share", home);
    snprintf(d3, sizeof(d3), "%s/.local/share/agent-search", home);
    mkdir(d1, 0755);
    mkdir(d2, 0755);
    mkdir(d3, 0700);
    snprintf(path_out, cap, "%s/usage.jsonl", d3);
}

static void log_event(int argc, char **argv, int exit_code, double elapsed_ms,
                      uint64_t out_bytes, uint64_t err_bytes, int is_tty) {
    const char *disable = getenv("AGS_LOG");
    if (disable && strcmp(disable, "0") == 0) return;

    char log_path[PATH_MAX];
    mkdir_p_log_dir(log_path, sizeof(log_path));
    if (!log_path[0]) return;

    char cwd[PATH_MAX];
    if (!getcwd(cwd, sizeof(cwd))) strcpy(cwd, "");

    time_t now = time(NULL);
    struct tm tm_utc;
    gmtime_r(&now, &tm_utc);
    char ts[32];
    strftime(ts, sizeof(ts), "%Y-%m-%dT%H:%M:%SZ", &tm_utc);

    const char *subcmd = "";
    for (int i = 1; i < argc; ++i) {
        if (argv[i][0] != '-') {
            subcmd = argv[i];
            break;
        }
    }

    char *buf = NULL;
    size_t len = 0;
    FILE *mem = open_memstream(&buf, &len);
    if (!mem) return;

    uint64_t est_tokens = (out_bytes + 3) / 4;
    fprintf(mem, "{\"event\":\"ags_call\",\"ts\":\"%s\",\"cwd\":", ts);
    json_escape_append(mem, cwd);
    fprintf(mem, ",\"command\":");
    json_escape_append(mem, subcmd);
    fprintf(mem, ",\"args\":[");
    for (int i = 1; i < argc; ++i) {
        if (i > 1) fputc(',', mem);
        json_escape_append(mem, argv[i]);
    }
    fprintf(mem, "],\"exit_code\":%d,\"elapsed_ms\":%.2f,\"stdout_bytes\":%llu,"
                 "\"stderr_bytes\":%llu,\"est_tokens\":%llu,\"tty\":%s}\n",
            exit_code, elapsed_ms, (unsigned long long)out_bytes,
            (unsigned long long)err_bytes, (unsigned long long)est_tokens,
            is_tty ? "true" : "false");
    fclose(mem);

    if (buf && len > 0) {
        int fd = open(log_path, O_WRONLY | O_CREAT | O_APPEND, 0600);
        if (fd >= 0) {
            write_all(fd, buf, len);
            close(fd);
        }
    }
    free(buf);
}

int main(int argc, char **argv) {
    // For interactive MCP stdio mode, log start and exec directly to avoid buffering JSON-RPC.
    for (int i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "mcp") == 0) {
            log_event(argc, argv, 0, 0.0, 0, 0, isatty(1));
            argv[0] = (char *)REAL_AGS_BIN;
            execv(REAL_AGS_BIN, argv);
            perror("execv agent-search");
            return 127;
        }
    }

    int out_pipe[2], err_pipe[2];
    if (pipe(out_pipe) < 0 || pipe(err_pipe) < 0) {
        argv[0] = (char *)REAL_AGS_BIN;
        execv(REAL_AGS_BIN, argv);
        return 127;
    }

    int orig_tty = isatty(1);
    uint64_t t0 = monotonic_ns();
    pid_t pid = fork();
    if (pid < 0) {
        argv[0] = (char *)REAL_AGS_BIN;
        execv(REAL_AGS_BIN, argv);
        return 127;
    }
    if (pid == 0) {
        dup2(out_pipe[1], STDOUT_FILENO);
        dup2(err_pipe[1], STDERR_FILENO);
        close(out_pipe[0]); close(out_pipe[1]);
        close(err_pipe[0]); close(err_pipe[1]);
        argv[0] = (char *)REAL_AGS_BIN;
        execv(REAL_AGS_BIN, argv);
        _exit(127);
    }

    close(out_pipe[1]);
    close(err_pipe[1]);

    uint64_t out_bytes = 0, err_bytes = 0;
    struct pollfd pfds[2];
    pfds[0].fd = out_pipe[0]; pfds[0].events = POLLIN;
    pfds[1].fd = err_pipe[0]; pfds[1].events = POLLIN;
    int open_cnt = 2;
    char buf[16384];

    while (open_cnt > 0) {
        int r = poll(pfds, 2, -1);
        if (r < 0) {
            if (errno == EINTR) continue;
            break;
        }
        for (int i = 0; i < 2; ++i) {
            if (pfds[i].fd < 0) continue;
            if (pfds[i].revents & (POLLIN | POLLHUP | POLLERR)) {
                ssize_t n = read(pfds[i].fd, buf, sizeof(buf));
                if (n > 0) {
                    if (i == 0) {
                        write_all(STDOUT_FILENO, buf, (size_t)n);
                        out_bytes += (uint64_t)n;
                    } else {
                        write_all(STDERR_FILENO, buf, (size_t)n);
                        err_bytes += (uint64_t)n;
                    }
                } else {
                    close(pfds[i].fd);
                    pfds[i].fd = -1;
                    open_cnt--;
                }
            }
        }
    }

    int status = 0;
    while (waitpid(pid, &status, 0) < 0 && errno == EINTR) {}
    int rc = WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
    double elapsed_ms = (double)(monotonic_ns() - t0) / 1e6;

    log_event(argc, argv, rc, elapsed_ms, out_bytes, err_bytes, orig_tty);
    return rc;
}
