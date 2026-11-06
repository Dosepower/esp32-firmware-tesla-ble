"""J5: execute the production EV identity/config seam across an ev/config edit.

Production code is extracted verbatim from src/modules/ev/ev.{h,cpp}: parse_mac,
find_matching_ev_index, get_profile_mac, publish_profile_macs, get_live_identity,
publish_live_identity, the validator's post-validation block and (if present)
rebind_live_identity_after_config. Only Config/logger/task_scheduler are host fakes.
The fake task queue is drained only AFTER the edited config was committed, exactly
like a scheduleOnce() task that runs in a later main-loop iteration.

Contract under test:
  * during an ev/config transition the live identity is never authority (fail closed);
  * an edit that leaves the active physical profile/MAC unchanged must not block Tesla
    actions until the next replug (bug J5 in the C1 review);
  * an edit that changes/reorders/wildcards the active profile stays fail closed until
    the next physical session (same as upstream active_ev_index semantics);
  * injected EVs are never published as SLAC authority; File restores never invalidate.
"""
from pathlib import Path
import os
import re
import subprocess
import tempfile
import unittest

S = Path(__file__).resolve().parents[2]


def function(text, signature):
    start = text.index(signature)
    opening = text.index("{", start)
    depth = 1
    end = opening + 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:end] + "\n"


def sources():
    cpp = (S / 'src/modules/ev/ev.cpp').read_text()
    h = (S / 'src/modules/ev/ev.h').read_text()
    marker = '// Validation/replacement is main-task-only.'
    start = cpp.index(marker)
    end = cpp.index('publish_profile_macs(update);', start) + len('publish_profile_macs(update);')
    tail = cpp[start:end]
    members = [
        function(cpp, 'int Ev::find_matching_ev_index(').replace('Ev::find_matching_ev_index', 'find_matching_ev_index'),
        function(cpp, 'uint64_t Ev::get_profile_mac(int index) const').replace('Ev::get_profile_mac', 'get_profile_mac'),
        function(cpp, 'void Ev::publish_profile_macs(const Config &update)').replace('Ev::publish_profile_macs', 'publish_profile_macs'),
        function(h, 'LiveIdentity get_live_identity() const'),
        function(h, 'void publish_live_identity()'),
    ]
    rebind = 'void Ev::rebind_live_identity_after_config()'
    has_rebind = rebind in cpp
    if has_rebind:
        members.append(function(cpp, rebind).replace('Ev::rebind_live_identity_after_config', 'rebind_live_identity_after_config'))
    return function(cpp, 'static bool parse_mac('), members, tail, has_rebind


HARNESS = r'''
#include <atomic>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <functional>
#include <memory>
#include <string>
#include <vector>
#define ASSERT_MAIN_THREAD() do {} while (0)
constexpr int EV_MAX_EVS = 16, EV_MAC_ADDRESS_LENGTH = 6, EV_MAC_STRING_LENGTH = 17;
enum class ConfigSource { File, API, MQTT };
using String = std::string;
struct Logger { void printfln(const char *, ...) {} } logger;
struct Scheduler {
    std::vector<std::function<void(void)>> queue;
    uint64_t scheduleOnce(std::function<void(void)> &&fn, int = 0) { queue.push_back(std::move(fn)); return queue.size(); }
    void run() { auto q = std::move(queue); queue.clear(); for (auto &f : q) { f(); } }
} task_scheduler;
struct Config {
    std::string text;
    std::vector<Config> profiles;
    const Config *get(const char *) const { return this; }
    const Config *get(unsigned i) const { return &profiles.at(i); }
    unsigned count() const { return profiles.size(); }
    const std::string &asString() const { return text; }
};
PARSER
struct Ev {
    Config config;
    int active_ev_index = -1;
    uint64_t session_generation = 0, active_ev_mac = 0;
    bool active_ev_injected = false;
    std::atomic<uint32_t> profile_revision{0};
    std::atomic<uint64_t> profile_macs[EV_MAX_EVS]{};
    std::atomic<uint32_t> live_revision{0};
    std::atomic<uint64_t> live_generation{0}, live_mac{0};
    std::atomic<int> live_index{-1};
    struct LiveIdentity { uint64_t generation; int index; uint64_t mac; };
MEMBERS
    // Validator post-validation block, verbatim.
    void validate_tail(Config &update, ConfigSource source) {
TAIL
    }
};
constexpr uint64_t M = 0x112233445566ULL;
static Config profiles(std::vector<std::string> macs) { Config c; for (auto &m : macs) { c.profiles.push_back({m, {}}); } return c; }
static void connect(Ev &ev, int index, uint64_t mac, bool injected) {
    // Same field transitions as Ev::on_ev_connected: odd first, then publish.
    ev.live_revision.fetch_or(1); ++ev.session_generation;
    ev.active_ev_index = index; ev.active_ev_mac = mac; ev.active_ev_injected = injected;
    ev.publish_live_identity();
}
static void edit(Ev &ev, Config update, ConfigSource source = ConfigSource::API) {
    ev.validate_tail(update, source);
    if (source != ConfigSource::File) {
        auto t = ev.get_live_identity();
        assert(t.generation == UINT64_MAX && t.index == -1 && t.mac == 0 && "transition is never authority");
    }
    ev.config = update; // API commits the validated replacement
    task_scheduler.run(); // later main-loop iteration
}
static bool blocked(const Ev &ev) { auto l = ev.get_live_identity(); return l.generation == UINT64_MAX && l.index == -1 && l.mac == 0; }
static std::unique_ptr<Ev> fresh(std::vector<std::string> macs, int index, uint64_t mac, bool injected = false) {
    auto ev = std::make_unique<Ev>(); ev->config = profiles(macs); ev->publish_profile_macs(ev->config);
    connect(*ev, index, mac, injected); return ev;
}
int main(int argc, char **argv) {
    const std::string mode = argc > 1 ? argv[1] : "";
    if (mode == "unrelated") {
        auto ev = fresh({"11:22:33:44:55:66", "AA:BB:CC:DD:EE:FF"}, 0, M);
        auto before = ev->get_live_identity();
        assert(before.generation == 1 && before.index == 0 && before.mac == M);
        edit(*ev, profiles({"11:22:33:44:55:66", "AA:BB:CC:DD:EE:FF"})); // e.g. name/capacity edit
        auto after = ev->get_live_identity();
        if (blocked(*ev)) { std::puts("BLOCKED after unrelated ev/config edit until replug"); return 3; }
        assert(after.generation == 1 && after.index == 0 && after.mac == M && "unchanged identity re-admitted, same session");
        edit(*ev, profiles({"11:22:33:44:55:66", "AA:BB:CC:DD:EE:FF"}));
        edit(*ev, profiles({"11:22:33:44:55:66"})); // deleting another profile keeps index 0
        assert(ev->get_live_identity().index == 0 && ev->get_live_identity().generation == 1);
    } else if (mode == "changed") {
        auto ev = fresh({"11:22:33:44:55:66"}, 0, M);
        edit(*ev, profiles({"11:22:33:44:55:67"}));
        assert(blocked(*ev) && "changed active profile MAC stays fail closed");
        edit(*ev, profiles({"11:22:33:44:55:66"})); // changing it back does not restore within the session
        assert(ev->get_live_identity().index == 0 && ev->get_live_identity().generation == 1 && "same physical session, same profile again");
        connect(*ev, 0, M, false); // next physical session
        assert(ev->get_live_identity().generation == 2 && ev->get_live_identity().index == 0);
    } else if (mode == "reordered") {
        auto ev = fresh({"11:22:33:44:55:66", "AA:BB:CC:DD:EE:FF"}, 0, M);
        edit(*ev, profiles({"AA:BB:CC:DD:EE:FF", "11:22:33:44:55:66"}));
        assert(blocked(*ev) && "profile index change is an identity change");
    } else if (mode == "wildcard") {
        auto ev = fresh({"11:22:33:44:55:66"}, 0, M);
        edit(*ev, profiles({"11:22:33:xx:xx:xx"}));
        assert(blocked(*ev) && "wildcard profile is never Tesla authority");
    } else if (mode == "file") {
        auto ev = fresh({"11:22:33:44:55:66"}, 0, M);
        edit(*ev, profiles({"11:22:33:44:55:66"}), ConfigSource::File);
        assert(task_scheduler.queue.empty());
        assert(ev->get_live_identity().index == 0 && ev->get_live_identity().generation == 1);
    } else if (mode == "injected") {
        auto ev = fresh({"11:22:33:44:55:66"}, 0, M, true);
        assert(ev->get_live_identity().index == -1 && ev->get_live_identity().mac == 0);
        edit(*ev, profiles({"11:22:33:44:55:66"}));
        auto l = ev->get_live_identity();
        assert(l.index == -1 && l.mac == 0 && "injected EV never becomes SLAC authority");
    } else if (mode == "nosession") {
        auto ev = fresh({"11:22:33:44:55:66"}, -1, 0);
        edit(*ev, profiles({"11:22:33:44:55:66"}));
        auto l = ev->get_live_identity();
        assert(l.index == -1 && l.mac == 0);
        connect(*ev, 0, M, false);
        assert(ev->get_live_identity().index == 0);
    } else if (mode == "unmatched") {
        auto ev = fresh({}, -1, M); // physical EV without WARP profile
        edit(*ev, profiles({"11:22:33:44:55:66"})); // profile added while plugged in
        auto l = ev->get_live_identity();
        assert(l.index != 0 && "new profile is only bound by the next physical session (upstream semantics)");
    } else if (mode == "pending") {
        auto ev = fresh({"11:22:33:44:55:66"}, 0, M);
        Config u = profiles({"11:22:33:44:55:66"});
        ev->validate_tail(u, ConfigSource::API); ev->config = u;   // task 1 queued
        Config v = profiles({"11:22:33:44:55:67"});
        ev->validate_tail(v, ConfigSource::API); ev->config = v;   // task 2 queued
        task_scheduler.run();
        assert(blocked(*ev) && "latest committed config decides");
    } else {
        return 2;
    }
    std::printf("PASS %s\n", mode.c_str());
    return 0;
}
'''


class EvConfigLiveIdentity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        parser, members, tail, cls.has_rebind = sources()
        code = HARNESS.replace('PARSER', parser).replace('MEMBERS', ''.join(members)).replace('TAIL', tail)
        cls.td = tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR'))
        p = Path(cls.td.name)
        (p / 'test.cpp').write_text(code)
        cmd = ['g++', '-std=c++20', '-Wall', '-Wextra', '-Werror', '-Wno-unused-function', '-g']
        if os.environ.get('TESLA_EV_SANITIZE') == '1':
            cmd += ['-fsanitize=address,undefined', '-fno-omit-frame-pointer']
        subprocess.run(cmd + [str(p / 'test.cpp'), '-o', str(p / 'test')], check=True)
        cls.exe = p / 'test'

    @classmethod
    def tearDownClass(cls):
        cls.td.cleanup()

    def run_mode(self, mode):
        r = subprocess.run([str(self.exe), mode], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, f'{mode}: rc={r.returncode} {r.stdout}{r.stderr}')

    def test_unrelated_edit_keeps_identity_after_commit(self):
        self.run_mode('unrelated')

    def test_changed_mac_fails_closed_until_replug(self):
        self.run_mode('changed')

    def test_reordered_profiles_fail_closed(self):
        self.run_mode('reordered')

    def test_wildcard_never_authority(self):
        self.run_mode('wildcard')

    def test_file_restore_never_invalidates(self):
        self.run_mode('file')

    def test_injected_never_authority(self):
        self.run_mode('injected')

    def test_no_session(self):
        self.run_mode('nosession')

    def test_profile_added_while_plugged_binds_next_session(self):
        self.run_mode('unmatched')

    def test_latest_committed_config_decides(self):
        self.run_mode('pending')

    def test_rebind_scheduled_only_for_non_file_edits(self):
        _, _, tail, _ = sources()
        self.assertIn('source != ConfigSource::File', tail)
        self.assertRegex(tail, r'task_scheduler\.scheduleOnce\(')


if __name__ == '__main__':
    unittest.main()
