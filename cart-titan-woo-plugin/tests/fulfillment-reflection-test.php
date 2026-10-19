<?php
define('ABSPATH', __DIR__);
function add_action(...$args) {}
function add_filter(...$args) {}
function clean_post_cache($id) {}
function has_action(...$args) { return 10; }
function remove_action(...$args) {}
function wc_get_order_statuses() { return ['wc-processing'=>'Processing','wc-shipped'=>'Shipped','wc-completed'=>'Completed']; }
function wc_format_decimal($value,$places) { return number_format((float)$value,$places,'.',''); }
class WP_Error { public function __construct(public $code,public $message,public $data) {} }
class WC_Order {
    public string $status='processing'; public array $meta=[]; public int $saves=0; public array $notes=[];
    public function get_status(){return $this->status;}
    public function get_meta($key){return $this->meta[$key]??'';}
    public function get_total(){return '11000.00';}
    public function get_currency(){return 'NGN';}
    public function get_date_paid(){return new DateTimeImmutable('2026-10-19T12:00:00Z');}
    public function update_meta_data($key,$value){$this->meta[$key]=$value;}
    public function set_status($value){$this->status=$value;}
    public function save(){ $this->saves++; if ($this->get_meta('_ct_fulfillment_reflected_status')!==$this->status) throw new RuntimeException('Marker missing at save'); }
    public function add_order_note($note){$this->notes[]=$note;}
}
$order=new WC_Order();
function wc_get_order($id){global $order;return (int)$id===41?$order:false;}
class Request extends ArrayObject {public array $body;public function get_json_params(){return $this->body;}}
$wpdb=new class {
    public bool $busy=false; public string $prefix='wp_'; public string $posts='wp_posts'; public string $last_error=''; public ?string $concurrent_status=null;
    public function prepare($sql,$arg){return $sql.' '.$arg;}
    public function query($sql){return 1;}
    public function get_var($sql){
        global $order;
        if(str_contains($sql,'@@in_transaction')) return $this->busy?1:0;
        return 'wc-'.($this->concurrent_status ?? $order->status);
    }
};
require __DIR__.'/../includes/class-ct-woo-fulfillment-reflection.php';
$service=new CT_Woo_Fulfillment_Reflection();
$request=new Request(['id'=>41]);
$request->body=['target_status'=>'shipped','event_id'=>'12345678-1234-1234-1234-123456789012','expected_total'=>'11000.00','expected_currency'=>'NGN'];
function check($value,$message){if(!$value)throw new RuntimeException($message);}
check($service->reflect($request)['changed']===true,'First dispatch');
check($service->reflect($request)['changed']===false,'Lost response is idempotent');
check($order->saves===1 && count($order->notes)===1,'No duplicate save or note');
check(!$service->allow_email(true,$order),'No duplicate direct email');
check(!$service->allow_stock_reduction(true,41),'No extra stock deduction');
check(!$service->allow_queued_email(true,'woocommerce_order_status_shipped',[41]),'No deferred duplicate');
check($service->allow_queued_email(true,'woocommerce_order_fully_refunded',[41]),'Refund messages preserved');
$request->body['target_status']='completed';
check($service->reflect($request)['changed']===true,'Completion');
$request->body['target_status']='shipped';
check($service->reflect($request)['woo_status']==='completed','Never downgrade completed');
foreach(['on-hold','cancelled','refunded','pending','failed'] as $status){$order->status=$status;$r=$service->reflect($request);check($r instanceof WP_Error && $r->data['status']===409,'Protect '.$status);}
$order->status='processing';$request->body['expected_total']='10999';
check($service->reflect($request)->data['status']===409,'Protect amount change');
$request->body['expected_total']='11000';
$wpdb->concurrent_status='on-hold';
check($service->reflect($request)->data['status']===409,'Protect concurrent native hold despite cached status');
$wpdb->concurrent_status=null;$wpdb->busy=true;
check($service->reflect($request)->data['status']===503,'Retry competing update');
check($order->get_total()==='11000.00' && $order->saves===2,'Financial facts unchanged');
echo "fulfillment-reflection-test: ok\n";
