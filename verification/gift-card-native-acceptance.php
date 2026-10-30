<?php
// Run with wp eval-file only against the isolated, outbound-blocked staging fixture.
if (wp_get_environment_type() !== 'staging' || !defined('WP_HTTP_BLOCK_EXTERNAL') || !WP_HTTP_BLOCK_EXTERNAL || DB_NAME !== 'woo_fee_test') {
    throw new RuntimeException('Refusing to run outside isolated fee fixture');
}
if (!defined('WOOCOMMERCE_CHECKOUT')) define('WOOCOMMERCE_CHECKOUT', true);
wc_load_cart();
add_filter('woocommerce_cart_ready_to_calc_shipping', '__return_true');
add_filter('pre_wp_mail', '__return_true');
add_action('woocommerce_cart_calculate_fees', function($cart) {
    $cart->add_fee('Transaction fees', ($cart->get_cart_contents_total()+$cart->get_shipping_total())*0.015+100, true, '');
},10);
$cases=[
    ['full',31275,0,32916.8,0,0,31275],
    ['partial',20000,0,15000,175,5175,15000],
    ['delivery-partial',20000,3000,22000,115,1115,22000],
    ['delivery-full',20000,3000,23000,0,0,23000],
];
$results=[];
foreach($cases as [$name,$price,$shipping,$credit,$expected_fee,$expected_cash,$expected_redemption]) {
    WC()->cart->empty_cart(); WC()->session->set('order_awaiting_payment',null);
    $product=new WC_Product_Simple();$product->set_name('Isolated fee '.$name);$product->set_sku('FIXTURE-'.wp_generate_uuid4());$product->set_regular_price($price);$product->set_virtual($shipping===0);$product->set_tax_status('none');$product->set_status('publish');$product->save();
    $gift=new YITH_YWGC_Gift_Card();$gift->gift_card_number='fixture-'.wp_generate_uuid4();$gift->update_balance($credit);$gift->update_amount($credit);$gift->save();
    WC()->customer->set_billing_country('NG'); WC()->customer->set_shipping_country('NG');WC()->customer->set_shipping_state('LA');WC()->customer->set_shipping_city('Lagos');
    $rates=function($rates,$package)use($shipping){return ['flat_rate:1'=>new WC_Shipping_Rate('flat_rate:1','Fixture delivery',$shipping,[],'flat_rate',1)];};
    add_filter('woocommerce_package_rates',$rates,100,2);
    WC()->session->set('shipping_for_package_0',null);WC()->session->set('chosen_shipping_methods',['flat_rate:1']);
    WC()->cart->add_to_cart($product->get_id());
    if(!WC()->cart->apply_coupon($gift->gift_card_number)) throw new RuntimeException('Fixture gift not applied');
    WC()->cart->calculate_totals();
    $first_total=WC()->cart->get_total('edit');
    WC()->cart->calculate_totals();
    if(WC()->cart->get_total('edit')!==$first_total)throw new RuntimeException('Repeated calculation changed total');
    if((new YITH_YWGC_Gift_Card(['ID'=>$gift->ID]))->get_balance()!=$credit)throw new RuntimeException('Recalculation debited credit');
    $fee=0;foreach(WC()->cart->get_fees() as $f)if($f->name==='Transaction fees')$fee+=(float)$f->amount;
    $cash=(float)WC()->cart->get_total('edit');
    $order_id=WC()->checkout()->create_order(['billing_first_name'=>'Fixture','billing_last_name'=>'Only','billing_email'=>'fixture@example.invalid','billing_country'=>'NG','payment_method'=>'']);
    if(is_wp_error($order_id))throw new RuntimeException($order_id->get_error_message());
    $order=wc_get_order($order_id);
    do_action('woocommerce_checkout_order_processed',$order_id,[],$order);
    $after=new YITH_YWGC_Gift_Card(['ID'=>$gift->ID]);
    $row=['case'=>$name,'fee'=>$fee,'cash'=>$cash,'saved_total'=>$order->get_total(),'shipping'=>$order->get_shipping_total(),'coupon_discount'=>$order->get_discount_total(),'shipping_credit'=>$order->get_meta('_ct_gift_card_shipping_credit_amount'),'credit_used'=>$credit-$after->get_balance(),'expected'=>[$expected_fee,$expected_cash,$expected_redemption]];
    $expected_shipping_credit=max(0,$expected_redemption-$price);
    $row['pass']=abs((float)$row['shipping_credit']-$expected_shipping_credit)<0.005&&abs($fee-$expected_fee)<0.005&&abs($cash-$expected_cash)<0.005&&abs((float)$order->get_total()-$expected_cash)<0.005&&abs($credit-$after->get_balance()-$expected_redemption)<0.005;
    $response=(new WC_REST_Orders_Controller())->prepare_object_for_response($order,new WP_REST_Request('GET'));
    $row['woo_payload']=$response->get_data();
    $results[]=$row;
    remove_filter('woocommerce_package_rates',$rates,100);
}
echo 'NATIVE_RESULTS='.wp_json_encode($results)."\n";
foreach($results as $row)if(!$row['pass'])throw new RuntimeException('Native gift acceptance failed: '.$row['case']);
