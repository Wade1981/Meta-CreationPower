package com.elr.dns.service.scheduling;

import com.elr.dns.service.geo.GeoLocation;
import com.elr.dns.service.store.ServiceInstanceRecord;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * 分层降级的边界情形是就近能力最容易出错的地方，因此逐条覆盖。
 */
@DisplayName("分层候选集选择")
class TieredCandidateSelectorTest {

    private static ServiceInstanceRecord instance(long id, String ip, String region) {
        return new ServiceInstanceRecord(id, "api.elr.com", ip, 443, 100, region, true,
                System.currentTimeMillis());
    }

    private static GeoLocation fujian() {
        return new GeoLocation("CN-FJ", "CN-EAST", "prefix-table");
    }

    @Test
    @DisplayName("客户端地域未知时应落到全局层，候选集为全部实例")
    void shouldFallBackToGlobalWhenClientUnknown() {
        List<ServiceInstanceRecord> all = List.of(
                instance(1, "10.0.0.1", "CN-FJ"),
                instance(2, "10.0.0.2", "CN-GD"));

        TierSelection selection = TieredCandidateSelector.select(all, null);

        assertThat(selection.tier()).isEqualTo(SchedulingTier.GLOBAL);
        assertThat(selection.candidates()).hasSize(2);
    }

    @Test
    @DisplayName("客户端地域为 default（不可用）时应落到全局层")
    void shouldFallBackToGlobalWhenClientRegionIsDefault() {
        List<ServiceInstanceRecord> all = List.of(instance(1, "10.0.0.1", "CN-FJ"));

        TierSelection selection = TieredCandidateSelector.select(
                all, new GeoLocation("default", null, "prefix-table"));

        assertThat(selection.tier()).isEqualTo(SchedulingTier.GLOBAL);
    }

    @Test
    @DisplayName("L1：同地域存在实例时应只在同地域内选择")
    void shouldPreferSameRegion() {
        ServiceInstanceRecord fj1 = instance(1, "10.0.0.1", "CN-FJ");
        ServiceInstanceRecord fj2 = instance(2, "10.0.0.2", "CN-FJ");
        ServiceInstanceRecord gd = instance(3, "10.0.0.3", "CN-GD");

        TierSelection selection = TieredCandidateSelector.select(List.of(fj1, fj2, gd), fujian());

        assertThat(selection.tier()).isEqualTo(SchedulingTier.SAME_REGION);
        assertThat(selection.candidates()).containsExactly(fj1, fj2);
        assertThat(selection.candidates()).doesNotContain(gd);
    }

    @Test
    @DisplayName("L2：同地域无实例但同大区有实例时应降级到同大区")
    void shouldFallBackToSameArea() {
        // 客户端在福建（CN-EAST），节点在山东（CN-EAST，同大区）与广东（CN-SOUTH，异大区）
        ServiceInstanceRecord shandong = instance(1, "10.0.0.1", "CN-SD");
        ServiceInstanceRecord guangdong = instance(2, "10.0.0.2", "CN-GD");

        TierSelection selection = TieredCandidateSelector.select(List.of(shandong, guangdong), fujian());

        assertThat(selection.tier()).isEqualTo(SchedulingTier.SAME_AREA);
        assertThat(selection.candidates()).containsExactly(shandong);
    }

    @Test
    @DisplayName("L3：同地域、同大区都没有实例时应降级到全局")
    void shouldFallBackToGlobalWhenNoNearbyInstance() {
        ServiceInstanceRecord guangdong = instance(1, "10.0.0.1", "CN-GD");
        ServiceInstanceRecord xinjiang = instance(2, "10.0.0.2", "CN-XJ");

        TierSelection selection = TieredCandidateSelector.select(List.of(guangdong, xinjiang), fujian());

        assertThat(selection.tier()).isEqualTo(SchedulingTier.GLOBAL);
        assertThat(selection.candidates()).hasSize(2);
    }

    @Test
    @DisplayName("实例未声明地域（default）时不得被当作同地域或同大区")
    void shouldIgnoreInstancesWithoutRegion() {
        ServiceInstanceRecord undeclared = instance(1, "10.0.0.1", "default");

        TierSelection selection = TieredCandidateSelector.select(List.of(undeclared), fujian());

        assertThat(selection.tier()).isEqualTo(SchedulingTier.GLOBAL);
        assertThat(selection.candidates()).containsExactly(undeclared);
    }

    @Test
    @DisplayName("全部实例都未声明地域时应等价于纯加权轮询（引入就近能力之前的行为）")
    void shouldDegradeToGlobalWhenNoInstanceDeclaresRegion() {
        List<ServiceInstanceRecord> all = List.of(
                instance(1, "10.0.0.1", "default"),
                instance(2, "10.0.0.2", "default"));

        TierSelection selection = TieredCandidateSelector.select(all, fujian());

        assertThat(selection.tier()).isEqualTo(SchedulingTier.GLOBAL);
        assertThat(selection.candidates()).isEqualTo(all);
    }

    @Test
    @DisplayName("客户端只给出地域未给出大区时，应能自行推导大区完成 L2 匹配")
    void shouldDeriveAreaWhenAbsent() {
        ServiceInstanceRecord shandong = instance(1, "10.0.0.1", "CN-SD");

        TierSelection selection = TieredCandidateSelector.select(
                List.of(shandong), new GeoLocation("CN-FJ", null, "prefix-table"));

        assertThat(selection.tier()).isEqualTo(SchedulingTier.SAME_AREA);
        assertThat(selection.candidates()).containsExactly(shandong);
    }

    @Test
    @DisplayName("单实例场景下三种情形都必须能选出该实例")
    void shouldAlwaysReturnSingleCandidate() {
        ServiceInstanceRecord only = instance(1, "10.0.0.1", "CN-FJ");
        List<ServiceInstanceRecord> all = List.of(only);

        assertThat(TieredCandidateSelector.select(all, fujian()).candidates()).containsExactly(only);
        assertThat(TieredCandidateSelector.select(all, null).candidates()).containsExactly(only);
        assertThat(TieredCandidateSelector.select(
                all, new GeoLocation("US-CA", "US", "prefix-table")).candidates()).containsExactly(only);
    }
}
