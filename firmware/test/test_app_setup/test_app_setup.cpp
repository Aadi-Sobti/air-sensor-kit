// Setup from the phone app over Bluetooth (custom sensor board): messages, answers, and when Bluetooth is on.
// Host tests only: no board exists yet, so nothing here proves that a phone can connect.
#include <unity.h>

#include <string>
#include <vector>

#include "app_setup.h"

using namespace core::appsetup;
using core::portal::Form;
using core::portal::Network;

void setUp() {}
void tearDown() {}

static std::string ask(Conversation& c, const std::string& req) {
  return c.handle(reinterpret_cast<const uint8_t*>(req.data()), req.size());
}

static std::string msg(uint8_t type, const std::vector<Field>& fields = {}) {
  std::string m(1, static_cast<char>(type));
  for (const Field& f : fields) TEST_ASSERT_TRUE(addField(m, f.tag, f.value));
  return m;
}

static std::vector<Field> fieldsOf(const std::string& r, uint8_t type, uint8_t status) {
  TEST_ASSERT_TRUE(r.size() >= 2 && r.size() <= kMaxMessage);
  TEST_ASSERT_EQUAL_UINT8(type, r[0]);
  TEST_ASSERT_EQUAL_UINT8(status, r[1]);
  std::vector<Field> f;
  TEST_ASSERT_TRUE(parseFields(reinterpret_cast<const uint8_t*>(r.data()) + 2, r.size() - 2, f));
  return f;
}

static const Field* find(const std::vector<Field>& f, uint8_t tag) {
  for (const Field& x : f)
    if (x.tag == tag) return &x;
  return nullptr;
}

static Phase phaseOf(Conversation& c) {
  std::vector<Field> f = fieldsOf(ask(c, msg(kStatus)), kStatus, kOk);
  return static_cast<Phase>(find(f, kPhase)->value[0]);
}

static std::vector<Field> goodSetup() {
  return {{kSsid, "Home; WiFi"}, {kPassword, "p\xC3\xA4ss:word"}, {kAddress, "123 Main St, Apt 4"},
          {kZip, "80301"}, {kIndoor, std::string(1, '\1')}};
}

static void test_hello() {
  Conversation c;
  c.begin("0.8.0", "esp32-4294967295");
  std::vector<Field> f = fieldsOf(ask(c, msg(kHello)), kHello, kOk);
  TEST_ASSERT_EQUAL_UINT8(kFormatVersion, find(f, kFormat)->value[0]);
  TEST_ASSERT_EQUAL_STRING("0.8.0", find(f, kFirmware)->value.c_str());
  TEST_ASSERT_EQUAL_STRING("esp32-4294967295", find(f, kDeviceId)->value.c_str());
  TEST_ASSERT_EQUAL_UINT8(0, find(f, kPhase)->value[0]);
}

// The app's tests (prosefire-alerts-app) check the same bytes, so the two sides can't drift apart unnoticed.
static void test_exact_bytes_shared_with_the_app() {
  Conversation c;
  c.begin("1.2", "esp32-7");
  std::string hello = ask(c, std::string("\x01", 1));
  TEST_ASSERT_TRUE(hello == std::string("\x01\x00\x01\x01\x01\x02\x03" "1.2" "\x03\x07" "esp32-7" "\x04\x01\x00", 22));
  c.setNetworks({{"Home", -48, true, 6}, {"Cafe", -80, false, 1}}, false);
  std::string nets = ask(c, std::string("\x02\x10\x01\x00", 4));
  TEST_ASSERT_TRUE(nets == std::string("\x02\x00\x14\x01\x00\x12\x06\xD0\x01" "Home" "\x12\x06\xB0\x00" "Cafe", 21));
  std::string setup = msg(kSetup, {{kSsid, "Home"}, {kPassword, "secret12"}, {kAddress, "1 A St"}, {kZip, "80301"},
                                   {kIndoor, std::string(1, '\0')}});
  TEST_ASSERT_TRUE(setup == std::string("\x03\x20\x04" "Home" "\x21\x08" "secret12" "\x22\x06" "1 A St" "\x23\x05" "80301"
                                        "\x24\x01\x00", 35));
  TEST_ASSERT_TRUE(ask(c, setup) == std::string("\x03\x00", 2));
  TEST_ASSERT_TRUE(ask(c, std::string("\x04", 1)) == std::string("\x04\x00\x04\x01\x01", 5));
}

static void test_setup_reaches_the_main_loop_once() {
  Conversation c;
  fieldsOf(ask(c, msg(kSetup, goodSetup())), kSetup, kOk);
  TEST_ASSERT_TRUE(Phase::kTesting == phaseOf(c));  // before the main loop has seen it
  c.setPhase(Phase::kIdle);                         // the main loop's older view must not undo that
  TEST_ASSERT_TRUE(Phase::kTesting == phaseOf(c));
  Form f;
  TEST_ASSERT_TRUE(c.takeSetup(f));
  TEST_ASSERT_EQUAL_STRING("Home; WiFi", f.ssid.c_str());
  TEST_ASSERT_EQUAL_STRING("p\xC3\xA4ss:word", f.password.c_str());
  TEST_ASSERT_EQUAL_STRING("123 Main St, Apt 4", f.address.c_str());
  TEST_ASSERT_EQUAL_STRING("80301", f.zip.c_str());
  TEST_ASSERT_TRUE(f.indoor);
  TEST_ASSERT_FALSE(c.takeSetup(f));
}

static void test_result_and_retry() {
  Conversation c;
  Form f;
  ask(c, msg(kSetup, goodSetup()));
  c.takeSetup(f);
  c.setPhase(Phase::kTesting);
  fieldsOf(ask(c, msg(kSetup, goodSetup())), kSetup, kBusy);  // tapped twice
  TEST_ASSERT_FALSE(c.takeSetup(f));
  c.setPhase(Phase::kFailed, Failure::kWrongPassword);
  std::vector<Field> st = fieldsOf(ask(c, msg(kStatus)), kStatus, kOk);
  TEST_ASSERT_EQUAL_UINT8(3, find(st, kPhase)->value[0]);
  TEST_ASSERT_EQUAL_UINT8(0, find(st, kFailure)->value[0]);
  fieldsOf(ask(c, msg(kSetup, goodSetup())), kSetup, kOk);  // try again
  TEST_ASSERT_TRUE(c.takeSetup(f));
  c.setPhase(Phase::kSuccess);
  st = fieldsOf(ask(c, msg(kStatus)), kStatus, kOk);
  TEST_ASSERT_EQUAL_UINT8(2, find(st, kPhase)->value[0]);
  TEST_ASSERT_NULL(find(st, kFailure));
  fieldsOf(ask(c, msg(kSetup, goodSetup())), kSetup, kBusy);  // already done
}

static void test_someone_uses_the_setup_page_meanwhile() {
  Conversation c;
  Form f;
  c.setPhase(Phase::kPageBusy);
  fieldsOf(ask(c, msg(kSetup, goodSetup())), kSetup, kBusy);
  TEST_ASSERT_FALSE(c.takeSetup(f));
  ask(c, msg(kNetworks, {{kRescan, ""}}));
  TEST_ASSERT_FALSE(c.takeRescan());  // a scan would disturb their test
  c.setPhase(Phase::kPageDone);
  fieldsOf(ask(c, msg(kSetup, goodSetup())), kSetup, kBusy);
  c.setPhase(Phase::kIdle);  // their test failed: free again
  fieldsOf(ask(c, msg(kSetup, goodSetup())), kSetup, kOk);
}

static bool bad(Conversation& c, std::vector<Field> in, uint8_t want) {
  std::vector<Field> f = fieldsOf(ask(c, msg(kSetup, in)), kSetup, kInvalid);
  Form form;
  TEST_ASSERT_FALSE(c.takeSetup(form));
  TEST_ASSERT_TRUE(Phase::kIdle == phaseOf(c));
  return f.size() == 1 && f[0].tag == kBadField && static_cast<uint8_t>(f[0].value[0]) == want;
}

static void test_each_field_is_checked() {
  Conversation c;
  auto with = [](size_t i, const std::string& v) {
    std::vector<Field> f = goodSetup();
    f[i].value = v;
    return f;
  };
  TEST_ASSERT_TRUE(bad(c, with(0, ""), kSsid));
  TEST_ASSERT_TRUE(bad(c, with(0, std::string(33, 'x')), kSsid));
  TEST_ASSERT_TRUE(bad(c, with(0, std::string("Ho\0me", 5)), kSsid));  // would be cut off at the zero byte
  TEST_ASSERT_TRUE(bad(c, with(1, "short"), kPassword));
  TEST_ASSERT_TRUE(bad(c, with(1, std::string(65, 'x')), kPassword));
  TEST_ASSERT_TRUE(bad(c, with(2, "  "), kAddress));
  TEST_ASSERT_TRUE(bad(c, with(2, std::string(201, 'x')), kAddress));
  TEST_ASSERT_TRUE(bad(c, with(3, "8030"), kZip));
  TEST_ASSERT_TRUE(bad(c, with(3, "8030a"), kZip));
  TEST_ASSERT_TRUE(bad(c, with(4, "\2"), kIndoor));
  TEST_ASSERT_TRUE(bad(c, with(4, ""), kIndoor));
  std::vector<Field> all = fieldsOf(ask(c, msg(kSetup)), kSetup, kInvalid);
  TEST_ASSERT_EQUAL(4, all.size());  // an empty password means an open network
  Form f;
  fieldsOf(ask(c, msg(kSetup, with(1, ""))), kSetup, kOk);
  TEST_ASSERT_TRUE(c.takeSetup(f));
  Conversation spaces;
  fieldsOf(ask(spaces, msg(kSetup, with(0, " My WiFi "))), kSetup, kOk);
  TEST_ASSERT_TRUE(spaces.takeSetup(f));
  TEST_ASSERT_EQUAL_STRING(" My WiFi ", f.ssid.c_str());
}

static void test_largest_setup_fits() {
  std::vector<Field> f = {{kSsid, std::string(32, 's')}, {kPassword, std::string(64, 'a')},
                          {kAddress, std::string(200, 'd')}, {kZip, "80301"}, {kIndoor, std::string(1, '\0')}};
  Conversation c;
  fieldsOf(ask(c, msg(kSetup, f)), kSetup, kOk);
}

static void test_broken_messages() {
  Conversation c;
  fieldsOf(ask(c, ""), 0, kMalformed);
  fieldsOf(ask(c, std::string(kMaxMessage + 1, '\1')), 0, kMalformed);
  fieldsOf(ask(c, "\x09"), 9, kUnknownType);
  std::string good = msg(kSetup, goodSetup());
  for (size_t n = 1; n < good.size(); n++) {  // cut off anywhere: never accepted, never a crash
    Conversation d;
    Form f;
    TEST_ASSERT_NOT_EQUAL(kOk, ask(d, good.substr(0, n))[1]);
    TEST_ASSERT_FALSE(d.takeSetup(f));
  }
  fieldsOf(ask(c, msg(kHello, {{200, "from a newer app"}})), kHello, kOk);
  uint32_t x = 1;
  for (int i = 0; i < 20000; i++) {  // random bytes
    std::string r;
    x = x * 1664525u + 1013904223u;
    size_t n = (x >> 8) % 40;
    for (size_t k = 0; k < n; k++) {
      x = x * 1664525u + 1013904223u;
      r += static_cast<char>(k == 0 ? (x >> 24) % 6 : (x >> 24) & ((x >> 16) % 2 ? 0x2F : 0xFF));
    }
    std::string a = ask(c, r);
    TEST_ASSERT_TRUE(a.size() >= 2 && a.size() <= kMaxMessage);
  }
}

static void test_network_list_in_parts() {
  Conversation c;
  std::vector<Network> nets;
  for (int i = 0; i < 25; i++) nets.push_back({std::string(30, 'a') + std::to_string(10 + i), -40 - i, i % 2 == 0, 6});
  c.setNetworks(nets, false);
  std::vector<std::string> got;
  size_t from = 0;
  int parts = 0;
  for (; parts < 10; parts++) {
    std::vector<Field> f =
        fieldsOf(ask(c, msg(kNetworks, {{kFrom, std::string(1, static_cast<char>(from))}})), kNetworks, kOk);
    for (const Field& x : f)
      if (x.tag == kNetwork) {
        TEST_ASSERT_EQUAL_INT8(-40 - static_cast<int>(got.size()), x.value[0]);
        got.push_back(x.value.substr(2));
      }
    const Field* next = find(f, kNext);
    if (!next) break;
    TEST_ASSERT_EQUAL(got.size(), static_cast<uint8_t>(next->value[0]));
    from = got.size();
  }
  TEST_ASSERT_EQUAL(1, parts);  // 2 answers
  TEST_ASSERT_EQUAL(kMaxNetworks, got.size());
  for (size_t i = 0; i < got.size(); i++) TEST_ASSERT_EQUAL_STRING(nets[i].ssid.c_str(), got[i].c_str());
  fieldsOf(ask(c, msg(kNetworks, {{kFrom, "\xFF"}})), kNetworks, kOk);  // past the end: empty
}

static void test_rescan() {
  Conversation c;
  c.setNetworks({{"Old", -50, true, 1}}, false);
  std::vector<Field> f = fieldsOf(ask(c, msg(kNetworks, {{kRescan, ""}})), kNetworks, kOk);
  TEST_ASSERT_EQUAL_UINT8(1, find(f, kScanning)->value[0]);
  c.setNetworks({{"Old", -50, true, 1}}, false);  // the main loop hasn't started it yet
  f = fieldsOf(ask(c, msg(kNetworks)), kNetworks, kOk);
  TEST_ASSERT_EQUAL_UINT8(1, find(f, kScanning)->value[0]);
  TEST_ASSERT_TRUE(c.takeRescan());
  TEST_ASSERT_FALSE(c.takeRescan());
  c.setNetworks({{"New", -50, true, 1}}, false);
  f = fieldsOf(ask(c, msg(kNetworks)), kNetworks, kOk);
  TEST_ASSERT_EQUAL_UINT8(0, find(f, kScanning)->value[0]);
  TEST_ASSERT_EQUAL_STRING("New", find(f, kNetwork)->value.substr(2).c_str());
}

static void test_nothing_is_left_after_bluetooth_goes_off() {
  Conversation c;
  c.setNetworks({{"Home", -50, true, 1}}, false);
  ask(c, msg(kSetup, goodSetup()));
  c.forget();
  Form f;
  TEST_ASSERT_FALSE(c.takeSetup(f));
  TEST_ASSERT_TRUE(Phase::kIdle == phaseOf(c));
  TEST_ASSERT_NULL(find(fieldsOf(ask(c, msg(kNetworks)), kNetworks, kOk), kNetwork));
  std::string secret = "a long enough secret to live on the heap";
  const char* p = secret.data();
  size_t n = secret.size();
  wipe(secret);
  for (size_t i = 0; i < n; i++) TEST_ASSERT_EQUAL_UINT8(0, p[i]);
}

static void test_when_bluetooth_is_on() {
  TEST_ASSERT_TRUE(bluetoothWanted(true, 0, kAfterPhonesMs, false));
  TEST_ASSERT_FALSE(bluetoothWanted(false, 0, kAfterPhonesMs, false));  // set up and running
  TEST_ASSERT_FALSE(bluetoothWanted(false, 0, kAfterPhonesMs, true));
  TEST_ASSERT_FALSE(bluetoothWanted(true, 1, kAfterPhonesMs, false));  // the setup page has the radio to itself
  TEST_ASSERT_FALSE(bluetoothWanted(true, 0, kAfterPhonesMs - 1, false));
  TEST_ASSERT_TRUE(bluetoothWanted(true, 1, 0, true));  // don't cut off an app in the middle
}

static void test_guard_drops_strangers() {
  Guard g;
  uint32_t t = 0xFFFFF000u;  // the clock wraps during the test
  TEST_ASSERT_FALSE(g.shouldDrop(t));
  g.connected(t);
  TEST_ASSERT_FALSE(g.shouldDrop(t - 5));  // event newer than the loop's clock
  TEST_ASSERT_FALSE(g.shouldDrop(t + Guard::kProveMs - 1));
  TEST_ASSERT_TRUE(g.shouldDrop(t + Guard::kProveMs));
  g.disconnected(t);
  g.connected(t);
  g.wrongPassword();
  g.wrongPassword();
  TEST_ASSERT_FALSE(g.shouldDrop(t));
  g.wrongPassword();
  TEST_ASSERT_TRUE(g.shouldDrop(t));
}

static void test_guard_keeps_the_owner() {
  Guard g;
  g.connected(1000);
  g.wrongPassword();
  g.proved(5000);
  TEST_ASSERT_TRUE(g.isProved());
  TEST_ASSERT_FALSE(g.shouldDrop(5000 + Guard::kIdleMs - 1));
  g.request(200000);
  TEST_ASSERT_FALSE(g.shouldDrop(200000 + Guard::kIdleMs - 1));
  TEST_ASSERT_TRUE(g.shouldDrop(200000 + Guard::kIdleMs));
  g.disconnected(300000);
  TEST_ASSERT_FALSE(g.isProved());
  g.proved(300001);  // a late event for a connection that is gone
  TEST_ASSERT_FALSE(g.isProved());
}

static void test_guard_rests_after_many_strangers() {
  Guard g;
  for (int i = 0; i < Guard::kMaxFailedInARow - 1; i++) {
    g.connected(i);
    g.disconnected(i);
  }
  g.connected(50);
  g.proved(60);  // the owner got in: start counting again
  g.disconnected(70);
  for (int i = 0; i < Guard::kMaxFailedInARow; i++) {
    TEST_ASSERT_FALSE(g.resting(100));
    g.connected(100);
    g.disconnected(100);
  }
  TEST_ASSERT_TRUE(g.resting(100 + Guard::kRestMs - 1));
  TEST_ASSERT_FALSE(g.resting(100 + Guard::kRestMs));
  g.connected(200000);
  g.disconnected(200000);
  TEST_ASSERT_FALSE(g.resting(200000));
}

static void test_guard_switching_off_is_not_a_failure() {
  Guard g;
  for (int i = 0; i < 10; i++) {
    g.connected(1000);
    g.stopped();
    g.disconnected(1001);  // the event can still arrive afterwards
  }
  TEST_ASSERT_FALSE(g.resting(1002));
  TEST_ASSERT_FALSE(g.isConnected());
}

int main(int, char**) {
  UNITY_BEGIN();
  RUN_TEST(test_hello);
  RUN_TEST(test_exact_bytes_shared_with_the_app);
  RUN_TEST(test_setup_reaches_the_main_loop_once);
  RUN_TEST(test_result_and_retry);
  RUN_TEST(test_someone_uses_the_setup_page_meanwhile);
  RUN_TEST(test_each_field_is_checked);
  RUN_TEST(test_largest_setup_fits);
  RUN_TEST(test_broken_messages);
  RUN_TEST(test_network_list_in_parts);
  RUN_TEST(test_rescan);
  RUN_TEST(test_nothing_is_left_after_bluetooth_goes_off);
  RUN_TEST(test_when_bluetooth_is_on);
  RUN_TEST(test_guard_drops_strangers);
  RUN_TEST(test_guard_keeps_the_owner);
  RUN_TEST(test_guard_rests_after_many_strangers);
  RUN_TEST(test_guard_switching_off_is_not_a_failure);
  return UNITY_END();
}
